"""Tests for node wrapper classes."""

from systemrdl_utils import AddressMap, Field, Register, RegisterFile


class TestNodeBase:
    """Tests for Node base class behaviour."""

    def test_getattr_delegates_to_systemrdl_node(self, simple_reg_tree):
        """__getattr__ delegates to the underlying systemrdl node."""
        reg = simple_reg_tree.get_registers()[0]
        # absolute_address is a property on RegNode, not on our wrapper
        assert reg.absolute_address == 0x0

    def test_name_returns_inst_name(self, simple_reg_tree):
        reg = simple_reg_tree.get_registers()[0]
        assert reg.name == "ctrl"

    def test_path_default_separator(self, simple_reg_tree):
        reg = simple_reg_tree.get_registers()[0]
        assert reg.path() == "ctrl"

    def test_path_custom_separator(self, simple_reg_tree):
        field = simple_reg_tree.get_registers()[0][0]
        assert field.path(hier_separator="_") == "ctrl_enable"

    def test_parent_is_none_for_root(self, simple_reg_tree):
        assert simple_reg_tree.parent is None

    def test_parent_set_for_non_root(self, simple_reg_tree):
        reg = simple_reg_tree.get_registers()[0]
        assert reg.parent is simple_reg_tree

    def test_parent_chain(self, simple_reg_tree):
        field = simple_reg_tree.get_registers()[0][0]
        assert isinstance(field.parent, Register)
        assert isinstance(field.parent.parent, AddressMap)


class TestField:
    """Tests for Field wrapper properties."""

    def test_reset_value(self, simple_reg_tree):
        field = simple_reg_tree.get_registers()[0][0]  # enable
        assert field.reset == 0

    def test_reset_none_when_unset(self, tmp_path):
        from systemrdl_utils import compile_rdl

        rdl = tmp_path / "noreset.rdl"
        rdl.write_text("""\
addrmap noreset {
    default hw = r;
    reg r1 {
        field {} f1[8];
    };
    r1 reg0 @ 0x0;
};
""")
        tree = compile_rdl(rdl)
        field = tree.get_registers()[0][0]
        assert field.reset is None

    def test_onread_onwrite(self, simple_reg_tree):
        # Fields without explicit onread/onwrite should return None
        field = simple_reg_tree.get_registers()[0][0]
        assert field.onread is None
        assert field.onwrite is None

    def test_swmod_swacc(self, simple_reg_tree):
        field = simple_reg_tree.get_registers()[0][0]
        assert field.swmod is False
        assert field.swacc is False

    def test_get_bit_slice_multi_bit(self, simple_reg_tree):
        reg = simple_reg_tree.get_registers()[0]
        # mode is [7:4]
        mode = [f for f in reg if f.name == "mode"][0]
        assert mode.get_bit_slice() == "7:4"

    def test_get_bit_slice_single_bit(self, tmp_path):
        from systemrdl_utils import compile_rdl

        rdl = tmp_path / "singlebit.rdl"
        rdl.write_text("""\
addrmap sb {
    default hw = r;
    reg r1 {
        field {} flag[1] = 0;
    };
    r1 reg0 @ 0x0;
};
""")
        tree = compile_rdl(rdl)
        field = tree.get_registers()[0][0]
        assert field.get_bit_slice() == "0"

    def test_enum_property_accessible(self, enum_reg_tree):
        """Enum encode property is accessible via __getattr__ delegation."""
        field = enum_reg_tree.get_registers()[0][0]
        encode = field.get_property("encode")
        assert encode is not None


class TestRegister:
    """Tests for Register wrapper properties."""

    def test_regwidth(self, simple_reg_tree):
        reg = simple_reg_tree.get_registers()[0]
        assert reg.regwidth == 32

    def test_accesswidth(self, simple_reg_tree):
        reg = simple_reg_tree.get_registers()[0]
        assert reg.accesswidth == 32

    def test_is_wide_false(self, simple_reg_tree):
        reg = simple_reg_tree.get_registers()[0]
        assert reg.is_wide is False

    def test_is_wide_true(self, wide_reg_tree):
        reg = wide_reg_tree.get_registers()[0]
        assert reg.is_wide is True

    def test_subregs(self, wide_reg_tree):
        reg = wide_reg_tree.get_registers()[0]
        assert reg.subregs == 2

    def test_addressincr(self, wide_reg_tree):
        reg = wide_reg_tree.get_registers()[0]
        assert reg.addressincr == 4  # 32 // 8

    def test_get_subreg_fields(self, wide_reg_tree):
        reg = wide_reg_tree.get_registers()[0]
        subreg0 = reg.get_subreg_fields(0)
        subreg1 = reg.get_subreg_fields(1)
        assert len(subreg0) == 2
        assert len(subreg1) == 2
        assert {f.name for f in subreg0} == {"ctrl", "addr"}
        assert {f.name for f in subreg1} == {"data_lo", "data_hi"}

    def test_iteration_yields_fields(self, simple_reg_tree):
        reg = simple_reg_tree.get_registers()[0]
        fields = list(reg)
        assert all(isinstance(f, Field) for f in fields)
        assert len(fields) == 3

    def test_len(self, simple_reg_tree):
        reg = simple_reg_tree.get_registers()[0]
        assert len(reg) == 3

    def test_indexing(self, simple_reg_tree):
        reg = simple_reg_tree.get_registers()[0]
        assert isinstance(reg[0], Field)
        assert reg[0].name == "enable"

    def test_reversed(self, simple_reg_tree):
        reg = simple_reg_tree.get_registers()[0]
        names = [f.name for f in reversed(reg)]
        assert names == ["status", "mode", "enable"]


class TestAddressMap:
    """Tests for AddressMap wrapper properties."""

    def test_get_registers_flat(self, nested_regfile_tree):
        """get_registers() returns flat list through RegisterFiles."""
        regs = nested_regfile_tree.get_registers()
        assert len(regs) == 2
        assert all(isinstance(r, Register) for r in regs)

    def test_get_registers_through_nested_regfiles(self, nested_regfile_tree):
        """Recurses through nested RegisterFiles."""
        regs = nested_regfile_tree.get_registers()
        names = {r.name for r in regs}
        assert "inner_reg" in names
        assert "outer_reg" in names

    def test_get_registers_skips_child_addrmaps(self, child_addrmap_tree):
        """get_registers() silently skips child AddressMaps."""
        regs = child_addrmap_tree.get_registers()
        assert len(regs) == 1
        assert regs[0].name == "reg0"

    def test_get_addrmaps(self, child_addrmap_tree):
        """get_addrmaps() returns direct child AddressMaps."""
        addrmaps = child_addrmap_tree.get_addrmaps()
        assert len(addrmaps) == 1
        assert isinstance(addrmaps[0], AddressMap)
        assert addrmaps[0].name == "sub"

    def test_addrwidth(self, simple_reg_tree):
        # simple_reg_tree has one register at 0x0 with regwidth=32 (4 bytes)
        # size = 4, addrwidth = (4-1).bit_length() = 2
        assert simple_reg_tree.addrwidth == 2

    def test_accesswidth(self, simple_reg_tree):
        assert simple_reg_tree.accesswidth == 32

    def test_accesswidth_raises_no_registers(self, tmp_path):
        from systemrdl_utils import compile_rdl

        rdl = tmp_path / "empty.rdl"
        rdl.write_text("""\
addrmap inner {
    default hw = r;
    reg r1 {
        field {} f1[8] = 0;
    };
    r1 reg0 @ 0x0;
};
addrmap outer {
    inner sub @ 0x0;
};
""")
        tree = compile_rdl(rdl)
        # outer has no direct registers, only a child addrmap
        import pytest

        with pytest.raises(ValueError, match="has no registers"):
            _ = tree.accesswidth


class TestArrayNodes:
    """Tests for array node properties via __getattr__ delegation."""

    def test_array_properties_accessible(self, tmp_path):
        from systemrdl_utils import compile_rdl

        rdl = tmp_path / "array.rdl"
        rdl.write_text("""\
addrmap arr_map {
    default hw = r;
    reg arr_reg {
        field {} data[8] = 0;
    };
    arr_reg regs[4] @ 0x0 += 0x4;
};
""")
        tree = compile_rdl(rdl)
        regs = tree.get_registers()
        assert len(regs) == 4  # unrolled
        assert regs[0].is_array is True
        assert regs[0].current_idx == [0]
        assert regs[3].current_idx == [3]


class TestRegisterFile:
    """Tests for RegisterFile wrapper."""

    def test_registerfile_in_tree(self, nested_regfile_tree):
        """RegisterFile nodes exist in the tree as direct children."""
        regfiles = [c for c in nested_regfile_tree if isinstance(c, RegisterFile)]
        assert len(regfiles) == 1
        assert regfiles[0].name == "outer"

    def test_nested_registerfile(self, nested_regfile_tree):
        """Nested RegisterFile is a child of outer RegisterFile."""
        outer_rf = [c for c in nested_regfile_tree if isinstance(c, RegisterFile)][0]
        inner_rfs = [c for c in outer_rf if isinstance(c, RegisterFile)]
        assert len(inner_rfs) == 1
        assert inner_rfs[0].name == "inner"
