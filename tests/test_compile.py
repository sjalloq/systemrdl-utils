"""Tests for compile_rdl and build_tree convenience functions."""

import pytest
from systemrdl import RDLCompiler
from systemrdl.node import RootNode

from systemrdl_utils import (
    AddressMap,
    Field,
    Register,
    build_tree,
    compile_rdl,
)


class TestCompileRdl:
    """Tests for the compile_rdl convenience function."""

    def test_single_file(self, tmp_path):
        rdl = tmp_path / "test.rdl"
        rdl.write_text("""\
addrmap test {
    default hw = r;
    reg r1 { field {} f1[8] = 0; };
    r1 reg0 @ 0x0;
};
""")
        tree = compile_rdl(rdl)
        assert isinstance(tree, AddressMap)
        assert len(tree.get_registers()) == 1

    def test_multiple_files(self, tmp_path):
        """Cross-file type references work."""
        types_rdl = tmp_path / "types.rdl"
        types_rdl.write_text("""\
reg shared_reg {
    default hw = r;
    field {} data[16] = 0;
};
""")
        top_rdl = tmp_path / "top.rdl"
        top_rdl.write_text("""\
addrmap top {
    shared_reg s0 @ 0x0;
    shared_reg s1 @ 0x4;
};
""")
        tree = compile_rdl(types_rdl, top_rdl)
        assert len(tree.get_registers()) == 2

    def test_incl_search_paths(self, tmp_path):
        """Include search paths resolve `include directives."""
        inc_dir = tmp_path / "includes"
        inc_dir.mkdir()
        inc_file = inc_dir / "defs.rdl"
        inc_file.write_text("""\
reg inc_reg {
    default hw = r;
    field {} val[8] = 0;
};
""")
        top_rdl = tmp_path / "top.rdl"
        top_rdl.write_text("""\
`include "defs.rdl"
addrmap top {
    inc_reg r0 @ 0x0;
};
""")
        tree = compile_rdl(top_rdl, incl_search_paths=[inc_dir])
        assert len(tree.get_registers()) == 1

    def test_with_node_classes(self, tmp_path):
        class MyField(Field):
            pass

        rdl = tmp_path / "test.rdl"
        rdl.write_text("""\
addrmap test {
    default hw = r;
    reg r1 { field {} f1[8] = 0; };
    r1 reg0 @ 0x0;
};
""")
        tree = compile_rdl(rdl, node_classes={"field": MyField})
        field = tree.get_registers()[0][0]
        assert isinstance(field, MyField)

    def test_with_udps(self, tmp_path):
        """UDPs are registered and accessible via __getattr__."""
        from systemrdl.udp import UDPDefinition
        from systemrdl import component as comp

        class MyFlag(UDPDefinition):
            name = "my_flag"
            valid_type = bool
            valid_components = {comp.Field}
            default_assignment = False

        rdl = tmp_path / "test.rdl"
        rdl.write_text("""\
addrmap test {
    default hw = r;
    reg r1 {
        field {} f1[8] = 0;
        f1->my_flag = true;
    };
    r1 reg0 @ 0x0;
};
""")
        tree = compile_rdl(rdl, udps=[MyFlag])
        field = tree.get_registers()[0][0]
        assert field.get_property("my_flag") is True

    def test_compile_error_on_invalid_input(self, tmp_path):
        rdl = tmp_path / "bad.rdl"
        rdl.write_text("this is not valid RDL")
        with pytest.raises(Exception):
            compile_rdl(rdl)


class TestBuildTree:
    """Tests for the build_tree function."""

    def test_from_root_node(self, tmp_path):
        rdl = tmp_path / "test.rdl"
        rdl.write_text("""\
addrmap test {
    default hw = r;
    reg r1 { field {} f1[8] = 0; };
    r1 reg0 @ 0x0;
};
""")
        rdlc = RDLCompiler()
        rdlc.compile_file(str(rdl))
        root = rdlc.elaborate()
        assert isinstance(root, RootNode)

        tree = build_tree(root)
        assert isinstance(tree, AddressMap)
        assert len(tree.get_registers()) == 1

    def test_from_addrmap_node(self, tmp_path):
        rdl = tmp_path / "test.rdl"
        rdl.write_text("""\
addrmap test {
    default hw = r;
    reg r1 { field {} f1[8] = 0; };
    r1 reg0 @ 0x0;
};
""")
        rdlc = RDLCompiler()
        rdlc.compile_file(str(rdl))
        root = rdlc.elaborate()
        addrmap_node = root.top

        tree = build_tree(addrmap_node)
        assert isinstance(tree, AddressMap)
        assert len(tree.get_registers()) == 1

    def test_matches_compile_rdl_output(self, tmp_path):
        rdl = tmp_path / "test.rdl"
        rdl.write_text("""\
addrmap test {
    default hw = r;
    reg r1 { field {} f1[8] = 0; };
    r1 reg0 @ 0x0;
};
""")
        tree1 = compile_rdl(rdl)

        rdlc = RDLCompiler()
        rdlc.compile_file(str(rdl))
        root = rdlc.elaborate()
        tree2 = build_tree(root)

        # Same structure
        assert tree1.name == tree2.name
        assert len(tree1.get_registers()) == len(tree2.get_registers())
        assert tree1.get_registers()[0].name == tree2.get_registers()[0].name
