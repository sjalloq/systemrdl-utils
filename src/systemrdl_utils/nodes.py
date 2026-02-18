"""Node wrappers for systemrdl-compiler nodes.

Each wrapper inherits from UserList so that children are stored in self.data
and standard list operations (iteration, indexing, len, reversed) work
naturally. Attribute access is delegated to the underlying systemrdl-compiler
node via __getattr__, so all native properties remain accessible.
"""

from __future__ import annotations

from collections import UserList

from systemrdl.node import Node as RDLNode


class Node(UserList):
    """Base wrapper around a systemrdl-compiler node."""

    def __init__(self, node: RDLNode, parent: Node | None) -> None:
        super().__init__()
        self.node = node
        self.parent = parent

    def __getattr__(self, item: str):
        # Only called when normal attribute lookup fails.
        # Delegate to the underlying systemrdl-compiler node.
        return getattr(self.node, item)

    @property
    def name(self) -> str:
        return self.node.inst_name

    def path(
        self,
        hier_separator: str = ".",
        array_suffix: str = "[{index:d}]",
    ) -> str:
        return self.get_rel_path(
            self.owning_addrmap,
            hier_separator=hier_separator,
            array_suffix=array_suffix,
        )


class Field(Node):
    """Wrapper for a systemrdl-compiler FieldNode."""

    @property
    def reset(self) -> int | None:
        return self.get_property("reset")

    @property
    def onread(self):
        return self.get_property("onread")

    @property
    def onwrite(self):
        return self.get_property("onwrite")

    @property
    def swmod(self) -> bool:
        return self.get_property("swmod")

    @property
    def swacc(self) -> bool:
        return self.get_property("swacc")

    def get_bit_slice(self) -> str:
        if self.node.msb == self.node.lsb:
            return str(self.node.msb)
        return f"{self.node.msb}:{self.node.lsb}"


class Register(Node):
    """Wrapper for a systemrdl-compiler RegNode."""

    @property
    def regwidth(self) -> int:
        return self.get_property("regwidth")

    @property
    def accesswidth(self) -> int:
        return self.get_property("accesswidth")

    @property
    def is_wide(self) -> bool:
        return self.regwidth > self.accesswidth

    @property
    def subregs(self) -> int:
        return self.regwidth // self.accesswidth

    @property
    def addressincr(self) -> int:
        return self.accesswidth // 8

    def get_subreg_fields(self, subreg: int) -> list[Field]:
        aw = self.accesswidth
        return [f for f in self if f.msb // aw == subreg]


class RegisterFile(Node):
    """Wrapper for a systemrdl-compiler RegfileNode."""

    pass


class AddressMap(Node):
    """Wrapper for a systemrdl-compiler AddrmapNode."""

    def get_registers(self) -> list[Register]:
        def _collect(node: Node, regs: list[Register]) -> None:
            for child in node:
                if isinstance(child, RegisterFile):
                    _collect(child, regs)
                elif isinstance(child, Register):
                    regs.append(child)

        registers: list[Register] = []
        _collect(self, registers)
        return registers

    def get_addrmaps(self) -> list[AddressMap]:
        return [child for child in self if isinstance(child, AddressMap)]

    @property
    def addrwidth(self) -> int:
        return (self.size - 1).bit_length()

    @property
    def accesswidth(self) -> int:
        registers = self.get_registers()
        if not registers:
            raise ValueError(
                f"AddressMap '{self.name}' has no registers; "
                "cannot determine accesswidth"
            )
        return min(r.accesswidth for r in registers)
