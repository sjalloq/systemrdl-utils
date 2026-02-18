# systemrdl-utils: Implementation Specification

## Overview

`systemrdl-utils` is a Python library that provides enhanced node wrappers and
tree-building utilities on top of `systemrdl-compiler`. It bridges the gap
between systemrdl-compiler's walker/listener traversal pattern and the
random-access, attribute-rich node tree that downstream tools (RTL generators,
documentation exporters, verification models) need.

The library is intentionally minimal. It does not generate any output — it
provides the data layer that generators consume.

### Design Principles

1. **systemrdl-compiler nodes remain the source of truth.** Wrapper nodes
   delegate attribute access to the underlying `systemrdl.node.*` objects via
   `__getattr__`. No property values are cached or duplicated.
2. **Tree structure via `UserList`.** Each wrapper node is a list of its
   children. A `Register` contains `Field`s; an `AddressMap` contains
   `Register`s and `RegisterFile`s. This gives natural Python iteration,
   indexing, `len()`, `reversed()`, and slicing.
3. **Subclass-friendly.** The `Listener` accepts a `node_classes` dictionary so
   downstream packages can supply their own subclasses (e.g. `SvField(Field)`)
   without forking or monkey-patching.
4. **No output opinions.** The library provides properties and traversal — not
   templates, formatting, or file I/O.

### Package Coordinates

- **PyPI name:** `systemrdl-utils`
- **Import path:** `systemrdl_utils`
- **Python:** ≥ 3.10
- **Dependencies:** `systemrdl-compiler` (the only runtime dependency)
- **License:** MIT

---

## Repository Structure

```
systemrdl-utils/
├── pyproject.toml
├── README.md
├── LICENSE
├── src/
│   └── systemrdl_utils/
│       ├── __init__.py      # public API re-exports
│       ├── nodes.py         # Node, Field, Register, RegisterFile, AddressMap
│       ├── listener.py      # Parameterised Listener + tree builder
│       ├── compile.py       # Convenience compile_rdl/build_tree
│       └── utils.py         # Gap detection, field sorting utilities
└── tests/
    ├── conftest.py          # Shared fixtures (sample RDL files, compiled trees)
    ├── test_nodes.py
    ├── test_listener.py
    ├── test_compile.py
    └── test_utils.py
```

---

## Module Specifications

### `nodes.py` — Node Wrappers

#### `Node` (base class)

```python
class Node(UserList):
    """Base wrapper around a systemrdl-compiler node.

    Inherits from UserList so that children are stored in self.data and
    standard list operations (iteration, indexing, len, reversed) work
    naturally.

    Attributes not found on the wrapper are delegated to the underlying
    systemrdl node via __getattr__, so all properties from
    systemrdl.node.{AddrmapNode,RegNode,FieldNode,...} remain accessible.
    """

    def __init__(
        self,
        node: AddrmapNode | RegfileNode | RegNode | FieldNode,
        parent: "Node | None",
    ) -> None: ...

    def __getattr__(self, item): ...
        # Delegate to self.node

    @property
    def name(self) -> str: ...
        # Returns self.node.inst_name

    def path(
        self,
        hier_separator: str = ".",
        array_suffix: str = "[{index:d}]",
    ) -> str: ...
        # Returns get_rel_path relative to the owning addrmap (nearest
        # ancestor AddressMap) with the given formatting. For most designs
        # with a single top-level addrmap, this is effectively the root.
        # For full control, callers can use
        # self.node.get_rel_path(other_node) directly via __getattr__.
        # Default separator is "." (generic). Downstream tools override
        # as needed (e.g. "_" for SV signal names).
```

**Key decision — `path()` defaults:** The base class uses `.` separator and
`[n]` array suffix as these are the most natural generic representations.
Downstream tools that need SV-style names (`_` separator, `_{n}` suffix) should
either pass arguments explicitly or override in a subclass.

#### `Field(Node)`

Convenience properties wrapping `get_property()` calls. These are properties
that virtually every consumer needs, regardless of output format.

```python
class Field(Node):
    @property
    def reset(self) -> int | None: ...
        # get_property("reset")

    @property
    def onread(self) -> OnReadType | None: ...
        # get_property("onread")

    @property
    def onwrite(self) -> OnWriteType | None: ...
        # get_property("onwrite")

    @property
    def swmod(self) -> bool: ...
        # get_property("swmod")

    @property
    def swacc(self) -> bool: ...
        # get_property("swacc")

    def get_bit_slice(self) -> str: ...
        # "msb:lsb" or "bit" for single-bit fields
```

**What stays OUT of the base `Field`:** Anything that computes RTL-specific
derived values. Examples from peakrdl-sv that do NOT belong here:

- `needs_qe`, `needs_qre` (RTL write-enable logic)
- `get_reg2hw_struct_bits()`, `get_hw2reg_struct_bits()` (RTL struct sizing)
- `get_cpuif_bit_slice()` (sub-register offset calculation for RTL)
- `absolute_address` (field-level address — may be useful generically but
  requires careful thought about wide register semantics; defer to a future
  version if needed)

#### `Register(Node)`

```python
class Register(Node):
    @property
    def regwidth(self) -> int: ...
        # get_property("regwidth") — total width in bits

    @property
    def accesswidth(self) -> int: ...
        # get_property("accesswidth") — SW access width in bits

    @property
    def is_wide(self) -> bool: ...
        # regwidth > accesswidth

    @property
    def subregs(self) -> int: ...
        # regwidth // accesswidth — number of SW access windows

    @property
    def addressincr(self) -> int: ...
        # accesswidth // 8 — byte increment between sub-register addresses

    def get_subreg_fields(self, subreg: int) -> list[Field]: ...
        # Fields whose MSB falls within the given sub-register window.
        # Note: SystemRDL requires that a field does not span across an
        # accesswidth boundary, so field.msb // accesswidth will always
        # equal field.lsb // accesswidth for valid input. This invariant
        # is enforced by systemrdl-compiler during compilation.
        # Useful for both RTL (write-enable grouping) and docs (showing
        # which fields are in which access window for wide registers).
```

**Rationale for including `is_wide` / `subregs` / `get_subreg_fields()`:**
These describe the register's physical access geometry, not RTL implementation
details. A documentation exporter needs this to correctly render wide registers
(showing which fields are accessible at which offset). A verification model
needs it to correctly split reads/writes into access-width chunks.

#### `RegisterFile(Node)`

```python
class RegisterFile(Node):
    pass
```

Minimal wrapper. RegisterFiles are structural grouping — they don't carry
interesting properties beyond what `__getattr__` delegation provides.

#### `AddressMap(Node)`

```python
class AddressMap(Node):
    def get_registers(self) -> list[Register]: ...
        # Flattened list of all registers from all hierarchy levels.
        # Recurses through RegisterFiles at arbitrary depth.
        # Silently skips child AddressMaps (they are separate address
        # spaces and should be processed independently).

    def get_addrmaps(self) -> list[AddressMap]: ...
        # Direct child AddressMaps (sub-blocks). Not recursive.
        # Use this to discover sub-blocks for separate processing.

    @property
    def addrwidth(self) -> int: ...
        # (self.size - 1).bit_length() — minimum address bus width

    @property
    def accesswidth(self) -> int: ...
        # Minimum accesswidth across all registers.
        # Useful for determining the bus data width.
```

**`get_registers()` implementation:** Recurses through arbitrarily deep
RegisterFile nesting (SystemRDL permits RegisterFiles inside RegisterFiles).
Silently skips child AddressMaps — these represent separate address spaces and
consumers should walk into them explicitly via `get_addrmaps()`.

```python
def get_registers(self) -> list[Register]:
    def _collect(node, regs):
        for child in node:
            if isinstance(child, RegisterFile):
                _collect(child, regs)
            elif isinstance(child, Register):
                regs.append(child)
            # Skip AddressMaps and anything else
    registers = []
    _collect(self, registers)
    return registers

def get_addrmaps(self) -> list[AddressMap]:
    return [child for child in self if isinstance(child, AddressMap)]
```

---

### `listener.py` — Tree Builder

```python
class Listener(RDLListener):
    """Walks a systemrdl-compiler node tree and builds an in-memory tree of
    wrapper nodes.

    The node_classes parameter allows downstream packages to substitute their
    own subclasses for any node type. This is the primary extension mechanism.
    """

    def __init__(self, node_classes: dict[str, type] | None = None) -> None:
        self._classes = {
            "addrmap": AddressMap,
            "regfile": RegisterFile,
            "register": Register,
            "field": Field,
        }
        if node_classes:
            self._classes.update(node_classes)

        self._stack: list[Node] = []
        self.top_node: AddressMap | None = None

    @property
    def _current(self) -> Node:
        return self._stack[-1]

    def _push(self, node: Node) -> None:
        # Append to parent's child list (if parent exists), then push onto stack
        if self._stack:
            self._current.append(node)
        self._stack.append(node)

    def _pop(self) -> None:
        self.top_node = self._stack.pop()

    def enter_Addrmap(self, node: AddrmapNode) -> None:
        parent = self._current if self._stack else None
        self._push(self._classes["addrmap"](node, parent))

    def exit_Addrmap(self, node: AddrmapNode) -> None:
        self._pop()

    def enter_Regfile(self, node: RegfileNode) -> None:
        self._push(self._classes["regfile"](node, self._current))

    def exit_Regfile(self, node: RegfileNode) -> None:
        self._pop()

    def enter_Reg(self, node: RegNode) -> None:
        self._push(self._classes["register"](node, self._current))

    def exit_Reg(self, node: RegNode) -> None:
        self._pop()

    def enter_Field(self, node: FieldNode) -> None:
        self._push(self._classes["field"](node, self._current))

    def exit_Field(self, node: FieldNode) -> None:
        self._pop()

    def walk(self, node: RootNode | AddrmapNode, unroll: bool = True) -> None:
        if isinstance(node, RootNode):
            node = node.top
        RDLWalker(unroll=unroll).walk(node, self)
```

**Changes from peakrdl-sv's Listener:**

- `_active_node` → `_stack` (clearer name, as flagged by the REVISIT comment)
- `push`/`pop` → `_push`/`_pop` (private — callers use the enter/exit hooks)
- `node_classes` dict for dependency injection
- `enter_Addrmap` passes `parent=None` only for the root; nested AddressMaps
  get a parent reference (this fixes a subtle issue in the original where nested
  addrmaps always got `parent=None`)

---

### `compile.py` — Convenience Functions

Two entry points for different workflows:

```python
def build_tree(
    node: RootNode | AddrmapNode,
    *,
    node_classes: dict[str, type] | None = None,
) -> AddressMap:
    """Build a wrapper node tree from an already-elaborated systemrdl node.

    Use this when you have an existing RDLCompiler workflow (e.g. a PeakRDL
    plugin where compilation is handled externally) and just need the tree.

    Args:
        node: An elaborated RootNode or AddrmapNode from systemrdl-compiler.
        node_classes: Optional dict mapping node type keys ("addrmap",
            "regfile", "register", "field") to custom Node subclasses.

    Returns:
        The root AddressMap (or subclass) of the built tree.
    """
    listener = Listener(node_classes=node_classes)
    listener.walk(node)
    return listener.top_node


def compile_rdl(
    *rdl_files: str | Path,
    incl_search_paths: list[str | Path] | None = None,
    udps: list[type] | None = None,
    node_classes: dict[str, type] | None = None,
) -> AddressMap:
    """Compile RDL files and return a wrapper node tree.

    This is the all-in-one convenience function for standalone tools.
    It creates an RDLCompiler, registers any UDPs, compiles all input files,
    elaborates, and builds the tree.

    Named compile_rdl() rather than compile() to avoid shadowing the
    Python builtin.

    For full control over the compiler (e.g. setting parameters, multiple
    elaborate passes, conditional compilation), use RDLCompiler directly
    and pass the result to build_tree().

    Args:
        *rdl_files: One or more paths to .rdl files to compile.
        incl_search_paths: Optional list of directories to search for
            `include directives.
        udps: Optional list of UDP definition classes to register with the
            compiler before compilation. These are registered via
            RDLCompiler.register_udp().
        node_classes: Optional dict mapping node type keys to custom
            Node subclasses (passed through to build_tree).

    Returns:
        The root AddressMap of the compiled and built tree.

    Raises:
        systemrdl.RDLCompileError: If compilation fails.

    Example:
        # Simple case
        tree = compile_rdl("regs.rdl")

        # With UDPs and custom include paths
        tree = compile_rdl(
            "base.rdl", "overlay.rdl",
            incl_search_paths=["./rdl_includes"],
            udps=[MyVrbProperty, MyDocProperty],
        )

        # With custom node subclasses for SV generation
        tree = compile_rdl(
            "regs.rdl",
            node_classes={"field": SvField, "register": SvRegister},
        )
    """
    rdlc = RDLCompiler()

    if udps:
        for udp in udps:
            rdlc.register_udp(udp)

    if incl_search_paths:
        for p in incl_search_paths:
            rdlc.add_incl_search_path(str(p))

    for f in rdl_files:
        rdlc.compile_file(str(f))

    root = rdlc.elaborate()
    return build_tree(root, node_classes=node_classes)
```

---

### `utils.py` — Analysis Utilities

#### Gap / Reserved Bit Detection

```python
def get_field_gaps(register: Register) -> list[tuple[int, int]]:
    """Return bit ranges not covered by any field in the register.

    Useful for:
    - WaveDrom diagrams (rendering "reserved" grey blocks)
    - RTL generation (tying off unused bits)
    - Documentation tables (showing reserved ranges)

    Args:
        register: A Register node (or subclass).

    Returns:
        List of (high_bit, low_bit) tuples representing unoccupied ranges,
        sorted from MSB to LSB. Each tuple is always (high, low) matching
        the msb:lsb convention used in SystemRDL and RTL.
        Empty list if the register is fully covered.

    Examples:
        For a 32-bit register with fields at [7:0] and [31:24]:
        >>> get_field_gaps(reg)
        [(23, 8)]

        For a 32-bit register with fields at [1:0], [15:8], and [31:31]:
        >>> get_field_gaps(reg)
        [(30, 16), (7, 2)]
    """
```

#### Field Sorting

```python
def fields_by_offset(register: Register, *, msb_first: bool = True) -> list[Field]:
    """Return the register's fields sorted by bit position.

    systemrdl-compiler returns fields in declaration order, which may not
    match bit position order. This utility provides consistent ordering
    for rendering (docs, RTL).

    Args:
        register: A Register node.
        msb_first: If True (default), sort highest bit first.
            If False, sort lowest bit first.

    Returns:
        Sorted list of Field nodes.
    """
```

---

### `__init__.py` — Public API

```python
"""systemrdl-utils: Enhanced node wrappers for systemrdl-compiler."""

from .nodes import AddressMap, Field, Node, Register, RegisterFile
from .listener import Listener
from .compile import build_tree, compile_rdl
from .utils import get_field_gaps, fields_by_offset

__all__ = [
    "Node",
    "Field",
    "Register",
    "RegisterFile",
    "AddressMap",
    "Listener",
    "build_tree",
    "compile_rdl",
    "get_field_gaps",
    "fields_by_offset",
]
```

---

## `pyproject.toml`

```toml
[build-system]
requires = ["setuptools>=68.0", "setuptools-scm>=8.0"]
build-backend = "setuptools.backends._legacy:_Backend"

[project]
name = "systemrdl-utils"
dynamic = ["version"]
description = "Enhanced node wrappers and utilities for systemrdl-compiler"
readme = "README.md"
license = "MIT"
requires-python = ">=3.10"
authors = [
    { name = "Shareef Jalloq" },
]
dependencies = [
    "systemrdl-compiler>=1.27",
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0",
    "pytest-cov",
]

[tool.setuptools.packages.find]
where = ["src"]

[tool.setuptools_scm]
```

---

## Test Plan

### Test Fixtures (`conftest.py`)

Provide sample RDL as inline strings written to temporary files via `tmp_path`,
then compiled via `systemrdl_utils.compile_rdl()`. Four fixture designs covering
the key variations:

1. **Simple register** — 32-bit, single access width, mix of RW/RO/WO fields,
   some gaps.
2. **Wide register** — 64-bit regwidth, 32-bit accesswidth, fields spanning
   both sub-registers.
3. **Register with enums** — field using an enum type (verifies that enum
   properties are accessible via `__getattr__` delegation).
4. **Nested hierarchy** — AddressMap containing a RegisterFile containing
   registers, including nested RegisterFiles (verifies recursive
   `get_registers()` at arbitrary depth).
5. **Child AddressMap** — AddressMap containing registers and a child AddressMap
   (verifies `get_registers()` skips it and `get_addrmaps()` finds it).

Fixture pattern:

```python
@pytest.fixture
def simple_reg_tree(tmp_path):
    rdl = tmp_path / "simple.rdl"
    rdl.write_text("""
        addrmap simple {
            reg ctrl_reg {
                field {} enable[1:0];
                field {} mode[7:4];
            };
            ctrl_reg ctrl @ 0x0;
        };
    """)
    return compile_rdl(rdl)
```

### `test_nodes.py`

- `Node.__getattr__` delegates to underlying systemrdl node.
- `Node.name` returns `inst_name`.
- `Node.path()` returns correct relative path with default `.` separator.
- `Node.path()` respects custom separator arguments.
- `Node.parent` is `None` for root AddressMap.
- `Node.parent` is set correctly for non-root nodes.
- `Field.reset` returns correct value (including `None` for no reset).
- `Field.onread` / `Field.onwrite` return correct enum types.
- `Field.swmod` / `Field.swacc` return correct booleans.
- `Field.get_bit_slice()` returns `"msb:lsb"` for multi-bit and `"bit"` for
  single-bit.
- `Register.regwidth` / `Register.accesswidth` return correct values.
- `Register.is_wide` is `True` when `regwidth > accesswidth`.
- `Register.subregs` returns correct count.
- `Register.addressincr` returns `accesswidth // 8`.
- `Register.get_subreg_fields()` returns correct fields for each sub-register.
- `Register` iteration yields `Field` instances in declaration order.
- `Register` supports `len()`, indexing, `reversed()`.
- `AddressMap.get_registers()` returns flat list, recursing through
  RegisterFiles.
- `AddressMap.get_registers()` recurses through nested RegisterFiles
  (RegisterFile inside RegisterFile).
- `AddressMap.get_registers()` silently skips child AddressMaps.
- `AddressMap.get_addrmaps()` returns direct child AddressMaps.
- `AddressMap.addrwidth` returns correct bit width.
- `AddressMap.accesswidth` returns minimum across all registers.
- Array properties (`is_array`, `array_dimensions`, `current_idx`) are
  accessible via `__getattr__` delegation on unrolled array instances.

### `test_listener.py`

- Default `Listener` builds tree with base node classes.
- Custom `node_classes` are used for construction (pass a trivial subclass,
  verify `isinstance`).
- Partial `node_classes` override (e.g. only `field`) leaves others as defaults.
- Tree parent references are set correctly.
- Nested AddressMaps get parent references (not `None`).
- `unroll=True` expands arrays into individual instances.

### `test_compile.py`

- `compile_rdl()` with a single file returns an `AddressMap`.
- `compile_rdl()` with multiple files resolves cross-file references.
- `compile_rdl()` with `incl_search_paths` resolves includes.
- `compile_rdl()` with `node_classes` returns subclassed nodes.
- `compile_rdl()` with `udps` registers UDPs and makes their properties
  accessible via `__getattr__` on the resulting nodes.
- `build_tree()` from an already-elaborated `RootNode` matches `compile_rdl()`
  output.
- `build_tree()` from an `AddrmapNode` (not `RootNode`) works correctly.
- `compile_rdl()` raises `RDLCompileError` on invalid input.

### `test_utils.py`

- `get_field_gaps()` on a fully-covered register returns empty list.
- `get_field_gaps()` on a register with gaps returns correct `(high, low)`
  tuples sorted MSB to LSB.
- `get_field_gaps()` handles single-bit gaps.
- `get_field_gaps()` handles gap at MSB end and gap at LSB end.
- `get_field_gaps()` handles multiple disjoint gaps.
- `fields_by_offset()` with `msb_first=True` returns fields from high to low.
- `fields_by_offset()` with `msb_first=False` returns fields from low to high.
- `fields_by_offset()` matches declaration order when fields are already sorted.

---

## Downstream Usage Examples

### Documentation Exporter (sphinx-systemrdl)

Uses base classes directly, no subclassing needed:

```python
from systemrdl_utils import compile_rdl, get_field_gaps, fields_by_offset

tree = compile_rdl("regs.rdl")

for reg in tree.get_registers():
    # Generate WaveDrom JSON for bitfield diagram
    wavedrom = register_to_wavedrom(reg)  # local function

    # Generate field detail table
    for field in fields_by_offset(reg):
        row = [
            field.get_bit_slice(),
            field.name,
            str(field.reset),
            # ... access via __getattr__ for sw/hw properties
        ]
```

### RTL Generator (peakrdl-sv)

Subclasses the nodes to add RTL-specific computed properties:

```python
from systemrdl_utils import Field, Register, AddressMap, compile_rdl

class SvField(Field):
    @property
    def needs_qe(self) -> bool:
        return self.is_sw_writable and (self.swacc or self.swmod)
    # ... more RTL-specific properties

class SvRegister(Register):
    @property
    def is_reg2hw(self) -> bool:
        return self.needs_qe or self.needs_qre or self.has_hw_readable
    # ...

class SvAddressMap(AddressMap):
    @property
    def has_hw2reg(self) -> bool:
        return any(reg.is_hw2reg for reg in self.get_registers())
    # ...

# Build tree with SV-specific node classes
tree = compile_rdl(
    "regs.rdl",
    node_classes={
        "field": SvField,
        "register": SvRegister,
        "addrmap": SvAddressMap,
    },
)

# Templates use attribute access as before
# r.needs_qe, f.get_reg2hw_struct_bits(), etc.
```

### PeakRDL Plugin Context

When operating as a PeakRDL plugin, the compiler step is handled externally:

```python
from systemrdl_utils import build_tree

class MyExporter(ExporterSubcommandPlugin):
    def do_export(self, top_node: AddrmapNode, options) -> None:
        tree = build_tree(top_node, node_classes={...})
        # ... generate output
```

---

## Implementation Notes

### `__getattr__` Delegation

The `__getattr__` on `Node` should delegate to `self.node`. Since `__getattr__`
is only called when normal attribute lookup fails, this is safe — wrapper
properties take precedence, and anything the wrapper doesn't define falls
through to the systemrdl node. This means all of systemrdl-compiler's native
properties (`is_sw_readable`, `is_hw_writable`, `has_sw_writable`,
`implements_storage`, `external`, `width`, `msb`, `lsb`, `absolute_address`,
`get_property()`, etc.) are available without explicit wrapping.

### Parent References

The `parent` attribute is set on all nodes except the root AddressMap. This
enables upward traversal (e.g. `field.parent` → `Register`,
`register.parent` → `AddressMap` or `RegisterFile`). The root AddressMap
should have `parent = None`.

Note: in the current peakrdl-sv code, the parent is only set when `parent is
not None` (in the `__init__`), which means the root node has no `parent`
attribute at all (not even `None`). The new implementation should explicitly set
`self.parent = None` for the root to avoid `AttributeError`.

### UserList Semantics

`UserList` stores children in `self.data`. Appending a `Field` to a `Register`
means `register.data.append(field)`. Iteration, indexing, `len()`, `reversed()`
all work on `self.data`. When downstream code subclasses `Field`, the subclass
instances are what get stored — no special handling needed.

### Thread Safety

No thread safety guarantees. The node tree is built once and should be treated
as read-only after construction. This matches systemrdl-compiler's own model.

### Array Nodes

When `unroll=True` (the default), the `Listener` creates individual node
instances for each element of an array. The underlying systemrdl nodes expose
array-related properties (`is_array`, `array_dimensions`, `array_stride`,
`current_idx`) which are accessible via `__getattr__` delegation. The
`Node.path()` method's `array_suffix` parameter controls how array indices
appear in path strings. No additional wrapper properties are needed for arrays.

## Clarifying Q&A

### Questions

1. Node.path() — owning addrmap lookup: The spec says path() returns get_rel_path relative to "the owning addrmap (nearest ancestor AddressMap)." Should this walk up self.parent to find the nearest AddressMap ancestor, or should the root AddressMap be cached/stored on each node during tree construction? For nested addrmaps, should a Register inside a child AddressMap compute its path relative to that child AddressMap (its immediate owning addrmap), not the root? 

2. AddressMap.accesswidth: The spec says "minimum accesswidth across all registers." Should this use get_registers() (which recurses through RegisterFiles but skips child AddressMaps)? And what should happen if the AddressMap has no registers (e.g., it only contains child AddressMaps) — raise an error, or return a sensible default? 

3. compile_rdl UDP registration: The spec shows rdlc.register_udp(udp) but the systemrdl-compiler API actually uses RDLCompiler.register_udp(MyUdpDef) where MyUdpDef is a class inheriting from UserRdlDefinition. Should I just pass each element of the udps list directly to register_udp() as shown, trusting that the caller provides the right type? 

4. get_field_gaps() implementation detail: The spec gives the return signature as list[tuple[int, int]] with (high_bit, low_bit). Should I use field.high and field.low (systemrdl-compiler attributes), or field.msb and field.lsb? For standard (non-big-endian) fields these are equivalent, but they differ for fields in big-endian registers. Which should be the canonical bit positions for gap detection? 

5. Test scope: The spec mentions fixtures like "Register with enums" and testing cross-file references, include paths, and UDPs. These all require specific RDL constructs. Should I write realistic but minimal RDL for these, or do you have preferred sample RDL I should use? 

6. Node.__init__ signature: The spec shows the node parameter typed as AddrmapNode | RegfileNode | RegNode | FieldNode. Should Node.__init__ accept this union type, or just accept a generic systemrdl.node.Node (the base class in systemrdl-compiler)? Using the compiler's base Node type would be simpler and more extensible.

### Answers

1. path() owning addrmap: No need to walk parents or cache anything. The underlying systemrdl-compiler node already has an owning_addrmap property (accessible via __getattr__) that returns the nearest ancestor AddrmapNode. So the implementation is just:
pythondef path(self, hier_separator=".", array_suffix="[{index:d}]"):
    return self.get_rel_path(
        self.owning_addrmap,
        hier_separator=hier_separator,
        array_suffix=array_suffix,
    )
And yes — a Register inside a child AddressMap computes its path relative to that child AddressMap, not the root. That's exactly what owning_addrmap gives you.

2. AddressMap.accesswidth: Yes, use get_registers() (recurses through RegisterFiles, skips child AddressMaps). If there are no registers, raise ValueError — it's a programming error to ask for the access width of an addrmap that contains no registers. The caller should check before calling, or handle the exception.

3. UDP registration: Yes, just pass through directly. Trust the caller to provide the right type. No type checking or wrapping needed. It's their responsibility to pass UserRdlDefinition subclasses.

4. get_field_gaps() bit positions: Use field.high and field.low. These are the canonical bit position accessors in systemrdl-compiler that work correctly regardless of bit-ordering mode (lsb0 vs msb0). For the vast majority of designs (lsb0), high == msb and low == lsb, so it won't matter. But using high/low is correct for msb0 registers too, should anyone use them.

5. Test scope: Write minimal but realistic RDL. No special samples — just the simplest constructs that exercise each feature. For enums, a 2-value enum on a field. For cross-file, a type defined in one file and instantiated in another. For UDPs, a trivial boolean UDP. Keep them as short as possible while being valid SystemRDL.

6. Node.__init__ signature: Yes, use the compiler's base systemrdl.node.Node type. Simpler, more extensible, and avoids importing every concrete node type into nodes.py. The subclasses (Field, Register, etc.) don't need to further narrow the type since the Listener already ensures the right systemrdl node type is paired with the right wrapper class.