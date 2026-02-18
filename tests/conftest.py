"""Shared fixtures for systemrdl-utils tests."""

import pytest

from systemrdl_utils import compile_rdl


@pytest.fixture
def simple_reg_tree(tmp_path):
    """32-bit register with RW/RO/WO fields and gaps.

    Layout (32 bits):
      [31:24] - gap (8 bits)
      [23:16] - status (RO, 8 bits)
      [15:8]  - gap (8 bits)
      [7:4]   - mode (RW, 4 bits)
      [3:2]   - gap (2 bits)
      [1:0]   - enable (WO, 2 bits)
    """
    rdl = tmp_path / "simple.rdl"
    rdl.write_text("""\
addrmap simple {
    default hw = r;
    reg ctrl_reg {
        field {} enable[1:0] = 0;
        enable->sw = w;
        field {} mode[7:4] = 0;
        mode->sw = rw;
        field {} status[23:16] = 0;
        status->sw = r;
    };
    ctrl_reg ctrl @ 0x0;
};
""")
    return compile_rdl(rdl)


@pytest.fixture
def wide_reg_tree(tmp_path):
    """64-bit register with 32-bit access width.

    Layout (64 bits, accesswidth=32):
      [63:48] - data_hi (16 bits, subreg 1)
      [47:32] - data_lo (16 bits, subreg 1)
      [31:16] - addr (16 bits, subreg 0)
      [15:0]  - ctrl (16 bits, subreg 0)
    """
    rdl = tmp_path / "wide.rdl"
    rdl.write_text("""\
addrmap wide_map {
    default hw = r;
    reg wide_t {
        regwidth = 64;
        accesswidth = 32;
        field {} ctrl[15:0] = 0;
        field {} addr[31:16] = 0;
        field {} data_lo[47:32] = 0;
        field {} data_hi[63:48] = 0;
    };
    wide_t wreg @ 0x0;
};
""")
    return compile_rdl(rdl)


@pytest.fixture
def enum_reg_tree(tmp_path):
    """Register with an enum field."""
    rdl = tmp_path / "enum.rdl"
    rdl.write_text("""\
addrmap enum_map {
    default hw = r;
    enum op_mode_e {
        IDLE = 2'd0 { desc = "Idle mode"; };
        RUN  = 2'd1 { desc = "Run mode"; };
        HALT = 2'd2 { desc = "Halt mode"; };
    };
    reg status_reg {
        field {} mode[2] = 0;
        mode->encode = op_mode_e;
    };
    status_reg status @ 0x0;
};
""")
    return compile_rdl(rdl)


@pytest.fixture
def nested_regfile_tree(tmp_path):
    """Nested RegisterFile hierarchy.

    addrmap -> regfile_outer -> regfile_inner -> reg
                             -> reg
    """
    rdl = tmp_path / "nested.rdl"
    rdl.write_text("""\
addrmap nested {
    default hw = r;
    reg basic_reg {
        field {} data[8] = 0;
    };

    regfile inner_rf {
        basic_reg inner_reg @ 0x0;
    };

    regfile outer_rf {
        inner_rf inner @ 0x0;
        basic_reg outer_reg @ 0x10;
    };

    outer_rf outer @ 0x0;
};
""")
    return compile_rdl(rdl)


@pytest.fixture
def child_addrmap_tree(tmp_path):
    """AddressMap with registers and a child AddressMap.

    top_map:
      reg0 @ 0x0
      child_map @ 0x100:
        child_reg @ 0x0
    """
    rdl = tmp_path / "child_addrmap.rdl"
    rdl.write_text("""\
addrmap child_map {
    default hw = r;
    reg child_reg_t {
        field {} val[8] = 0;
    };
    child_reg_t child_reg @ 0x0;
};

addrmap top_map {
    default hw = r;
    reg top_reg_t {
        field {} data[32] = 0;
    };
    top_reg_t reg0 @ 0x0;
    child_map sub @ 0x100;
};
""")
    return compile_rdl(rdl)
