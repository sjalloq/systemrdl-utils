"""Tests for the Listener tree builder."""

import pytest
from systemrdl import RDLCompiler

from systemrdl_utils import (
    AddressMap,
    Field,
    Listener,
    Register,
    RegisterFile,
)
from systemrdl_utils.listener import Listener as ListenerDirect


def _compile_to_root(tmp_path, rdl_text):
    """Helper to compile RDL text and return the RootNode."""
    rdl = tmp_path / "test.rdl"
    rdl.write_text(rdl_text)
    rdlc = RDLCompiler()
    rdlc.compile_file(str(rdl))
    return rdlc.elaborate()


class TestDefaultListener:
    """Tests for default Listener behaviour."""

    def test_builds_tree_with_base_classes(self, simple_reg_tree):
        assert isinstance(simple_reg_tree, AddressMap)
        regs = simple_reg_tree.get_registers()
        assert len(regs) == 1
        assert isinstance(regs[0], Register)
        assert all(isinstance(f, Field) for f in regs[0])

    def test_parent_references(self, simple_reg_tree):
        reg = simple_reg_tree.get_registers()[0]
        assert reg.parent is simple_reg_tree
        for field in reg:
            assert field.parent is reg


class TestCustomClasses:
    """Tests for custom node_classes injection."""

    def test_custom_field_class(self, tmp_path):
        class MyField(Field):
            pass

        root = _compile_to_root(tmp_path, """\
addrmap test {
    default hw = r;
    reg r1 { field {} f1[8] = 0; };
    r1 reg0 @ 0x0;
};
""")
        listener = Listener(node_classes={"field": MyField})
        listener.walk(root)
        tree = listener.top_node
        field = tree.get_registers()[0][0]
        assert isinstance(field, MyField)

    def test_partial_override(self, tmp_path):
        """Overriding only 'field' leaves other classes as defaults."""

        class MyField(Field):
            pass

        root = _compile_to_root(tmp_path, """\
addrmap test {
    default hw = r;
    reg r1 { field {} f1[8] = 0; };
    r1 reg0 @ 0x0;
};
""")
        listener = Listener(node_classes={"field": MyField})
        listener.walk(root)
        tree = listener.top_node
        assert isinstance(tree, AddressMap)
        assert type(tree) is AddressMap  # not a subclass
        reg = tree.get_registers()[0]
        assert isinstance(reg, Register)
        assert type(reg) is Register
        assert isinstance(reg[0], MyField)


class TestNestedAddrmaps:
    """Tests for nested AddressMap handling."""

    def test_nested_addrmap_gets_parent(self, child_addrmap_tree):
        """Nested AddressMaps get a parent reference, not None."""
        child = child_addrmap_tree.get_addrmaps()[0]
        assert child.parent is child_addrmap_tree

    def test_nested_addrmap_is_addressmap(self, child_addrmap_tree):
        child = child_addrmap_tree.get_addrmaps()[0]
        assert isinstance(child, AddressMap)


class TestUnrolling:
    """Tests for array unrolling."""

    def test_unroll_true_expands_arrays(self, tmp_path):
        root = _compile_to_root(tmp_path, """\
addrmap test {
    default hw = r;
    reg r1 { field {} f1[8] = 0; };
    r1 regs[3] @ 0x0 += 0x4;
};
""")
        listener = Listener()
        listener.walk(root, unroll=True)
        tree = listener.top_node
        regs = tree.get_registers()
        assert len(regs) == 3

    def test_unroll_false_keeps_arrays(self, tmp_path):
        root = _compile_to_root(tmp_path, """\
addrmap test {
    default hw = r;
    reg r1 { field {} f1[8] = 0; };
    r1 regs[3] @ 0x0 += 0x4;
};
""")
        listener = Listener()
        listener.walk(root, unroll=False)
        tree = listener.top_node
        regs = tree.get_registers()
        assert len(regs) == 1  # single array node
