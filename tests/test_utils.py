"""Tests for analysis utilities."""

from systemrdl_utils import compile_rdl, get_field_gaps, fields_by_offset


class TestGetFieldGaps:
    """Tests for the get_field_gaps utility."""

    def test_fully_covered_register(self, tmp_path):
        """No gaps when register is fully covered."""
        rdl = tmp_path / "full.rdl"
        rdl.write_text("""\
addrmap test {
    default hw = r;
    reg r1 {
        field {} lo[16] = 0;
        field {} hi[16] = 0;
    };
    r1 reg0 @ 0x0;
};
""")
        tree = compile_rdl(rdl)
        reg = tree.get_registers()[0]
        assert get_field_gaps(reg) == []

    def test_gaps_in_middle(self, simple_reg_tree):
        """Gaps between fields are detected."""
        reg = simple_reg_tree.get_registers()[0]
        gaps = get_field_gaps(reg)
        # Layout: enable[1:0], mode[7:4], status[23:16]
        # Gaps: [31:24], [15:8], [3:2]
        assert (31, 24) in gaps
        assert (15, 8) in gaps
        assert (3, 2) in gaps

    def test_gaps_sorted_msb_to_lsb(self, simple_reg_tree):
        """Gaps are sorted from MSB to LSB."""
        reg = simple_reg_tree.get_registers()[0]
        gaps = get_field_gaps(reg)
        for i in range(len(gaps) - 1):
            assert gaps[i][0] > gaps[i + 1][0]

    def test_single_bit_gap(self, tmp_path):
        """Single-bit gaps are detected."""
        rdl = tmp_path / "sbitgap.rdl"
        rdl.write_text("""\
addrmap test {
    default hw = r;
    reg r1 {
        regwidth = 8;
        field {} lo[2:0] = 0;
        field {} hi[7:4] = 0;
    };
    r1 reg0 @ 0x0;
};
""")
        tree = compile_rdl(rdl)
        reg = tree.get_registers()[0]
        gaps = get_field_gaps(reg)
        assert gaps == [(3, 3)]

    def test_gap_at_msb_end(self, tmp_path):
        """Gap at the MSB end of the register."""
        rdl = tmp_path / "msbgap.rdl"
        rdl.write_text("""\
addrmap test {
    default hw = r;
    reg r1 {
        regwidth = 8;
        field {} lo[4] = 0;
    };
    r1 reg0 @ 0x0;
};
""")
        tree = compile_rdl(rdl)
        reg = tree.get_registers()[0]
        gaps = get_field_gaps(reg)
        assert gaps == [(7, 4)]

    def test_gap_at_lsb_end(self, tmp_path):
        """Gap at the LSB end of the register."""
        rdl = tmp_path / "lsbgap.rdl"
        rdl.write_text("""\
addrmap test {
    default hw = r;
    reg r1 {
        regwidth = 8;
        field {} hi[7:4] = 0;
    };
    r1 reg0 @ 0x0;
};
""")
        tree = compile_rdl(rdl)
        reg = tree.get_registers()[0]
        gaps = get_field_gaps(reg)
        assert gaps == [(3, 0)]

    def test_multiple_disjoint_gaps(self, simple_reg_tree):
        """Multiple disjoint gaps in a single register."""
        reg = simple_reg_tree.get_registers()[0]
        gaps = get_field_gaps(reg)
        assert len(gaps) == 3


class TestFieldsByOffset:
    """Tests for the fields_by_offset utility."""

    def test_msb_first(self, simple_reg_tree):
        """Default msb_first=True sorts high to low."""
        reg = simple_reg_tree.get_registers()[0]
        fields = fields_by_offset(reg)
        offsets = [f.low for f in fields]
        assert offsets == sorted(offsets, reverse=True)

    def test_lsb_first(self, simple_reg_tree):
        """msb_first=False sorts low to high."""
        reg = simple_reg_tree.get_registers()[0]
        fields = fields_by_offset(reg, msb_first=False)
        offsets = [f.low for f in fields]
        assert offsets == sorted(offsets)

    def test_all_fields_present(self, simple_reg_tree):
        """All fields are present in the result."""
        reg = simple_reg_tree.get_registers()[0]
        fields = fields_by_offset(reg)
        assert len(fields) == len(reg)
        assert set(f.name for f in fields) == set(f.name for f in reg)
