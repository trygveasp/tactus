import os

import pytest

from tactus.config_parser import ParsedConfig
from tactus.odbtools import BatorFromConfig
from tactus.tasks import obsconvert


da_config = {
    "general": {
        "times": {
            "basetime": "2024-06-01T00:00:00Z",
        }
    },
    "domain": {
        "gridtype": "cubic",
        "name": "DEMO_80x90_1000m",
        "nimax": 69,
        "njmax": 79,
        "tstep": 30,
        "xdx": 1000,
        "xdy": 1000,
        "xlatcen": 52.0,
        "xloncen": 4.9,
    },
    "da": {
        "bator": {
            "odb1_env": {
                "f_reclunit": "BYTE",
                "f_ufmtendian": "big",
                "to_odb_ecmwf": 0,
                "ec_meminfo": 0,
                "ec_linux_trbk": 1,
                "ec_mpi_atexit": 0,
                "omp_num_threads": 1,
                "mkl_dynamic": "FALSE",
                "dr_hook": 0,
                "dr_hook_silent": 1,
                "dr_hook_ignore_signals": -1,
                "bator_window_len": 180,
                "bator_window_shift": -90,
                "bator_slot_len": 0,
                "bator_center_len": 0,
                "bator_nbslot": 1,
                "odb_srcpath_ecma": "@WDIR@/ECMA",
                "odb_datapath_ecma": "@WDIR@/ECMA",
                "odb_srcpath_ccma": "@WDIR@/CCMA",
                "odb_datapath_ccma": "@WDIR@/CCMA",
                "odb_ecma_poolmask_file": "@WDIR@/ECMA/ECMA.poolmask",
                "odb_ccma_poolmask_file": "@WDIR@/CCMA/CCMA.poolmask",
                "odb_srcpath_rstbias": "@WDIR@/@ODB_BASE@",
                "swapp_odb_ioassign": "@WDIR@/@ODB_BASE@/IOASSIGN",
                "odb_io_method": 4,
                "odb_io_filesize": 128,
                "odb_io_grpsize": "@NPOOLS@",
                "odb_analysis_date": "@YYYY@@mm@@dd@",
                "odb_analysis_time": "@hh@@MM@@ss@",
                "time_init_yyyymmdd": "@YYYY@@mm@@dd@",
                "time_init_hhmmss": "@hh@@MM@@ss@",
                "odb_cma": "ECMA",
                "odb_mergeodb_direct": 0,
                "to_odb_swapout": 0,
                "odb_debug": 0,
                "odb_ctx_debug": 0,
                "odb_reproducible_seqno": 2,
                "odb_static_linking": 1,
                "odb_ecma_create_poolmask": 1,
                "odb_trace_file": "List_odb",
                "to_odb_debug": 0,
                "odb_trace_proc": 0,
                "odb_ccma_create_direct": 1,
                "odb_ccma_create_poolmask": 1,
            }
        },
    },
    "macros": {
        "select": {
            "default": {
                "ODBCONVERTER": "obsconvert",
                "DA_CONST_DIR": "@WDIR@/const",
            }
        }
    },
    "pgd": {
        "one_decade": True
    }
}


@pytest.fixture(name="ioassign_binary")
def fixture_ioassign_binary(tmpdir):
    dummy_binary = f"{tmpdir}/bin/IOASSIGN"
    os.makedirs(f"{tmpdir}/bin/", exist_ok=True)
    with open(dummy_binary, mode="w", encoding="utf-8") as fhandler:
        fhandler.write("#!/bin/bash\n")
        fhandler.write("echo 'Mock IOASSIGN called'\n")
        fhandler.write("touch IOASSIGN\n")
    os.chmod(dummy_binary, 0o755)
    return dummy_binary

@pytest.fixture(name="ioassign_binary_failing")
def fixute_ioassign_binary_failing(tmpdir):
    dummy_binary = f"{tmpdir}/bin/IOASSIGN_FAILING"
    os.makedirs(f"{tmpdir}/bin/", exist_ok=True)
    with open(dummy_binary, mode="w", encoding="utf-8") as fhandler:
        fhandler.write("#!/bin/bash\n")
        fhandler.write("echo 'Mock IOASSIGN failing called'\n")
        fhandler.write("echo 'Simulating failure'\n")
        fhandler.write("exit 1\n")
    os.chmod(dummy_binary, 0o755)
    return dummy_binary

@pytest.fixture(name="obsconvert_binary")
def fixture_obsconvert_binary(tmpdir):
    dummy_binary = tmpdir + "/obsconvert.x"
    with open(dummy_binary, mode="w", encoding="utf-8") as fhandler:
        fhandler.write("#!/bin/bash\n")
        fhandler.write("echo 'Mock OBSCONVERT called'\n")
        fhandler.write("touch ECMA.synop\n")
    os.chmod(dummy_binary, 0o755)
    return dummy_binary

@pytest.fixture(name="obsconvert_binary_failing")
def fixture_obsconvert_binary_failing(tmpdir):
    dummy_binary = tmpdir + "/obsconvert_FAILING"
    with open(dummy_binary, mode="w", encoding="utf-8") as fhandler:
        fhandler.write("#!/bin/bash\n")
        fhandler.write("echo 'Mock OBSCONVERT failing called'\n")
        fhandler.write("echo 'Simulating failure'\n")
        fhandler.write("exit 1\n")
    os.chmod(dummy_binary, 0o755)
    return dummy_binary

def create_ioassign(tmpdir, base, pools):
    dummy_script = f"{tmpdir}/create_ioassign_{base}_{pools}"
    with open(dummy_script, mode="w", encoding="utf-8") as fhandler:
        fhandler.write("#!/bin/bash\n")
        fhandler.write("set -x\n")
        fhandler.write("echo 'Mock create_ioassign called'\n")
        fhandler.write("env\n")
        fhandler.write("which IOASSIGN\n")
        fhandler.write("[ $? -ne 0 ] && echo 'IOASSIGN not found' && exit 1\n")
        fhandler.write("IOASSIGN\n")
    os.chmod(dummy_script, 0o755)
    return dummy_script


@pytest.fixture(name="input_data")
def fixture_input_data(tmpdir):
    
    input_data = {
      "obs_ingest": {
        "path": "/dev",
        "files": [
          {
            "null": "param.cfg"
          },
          "null",
        ]
      }
    }
    return input_data


@pytest.fixture(name="output_data")
def fixture_output_data(tmpdir):
    return {
      "obs_ingest": {
        "path": f"{tmpdir}/odb_archive",
        "files": [
          {
            "": "param.cfg"
          },
          "ECMA.synop",
        ]
      }
    }


def test_bator(mocker, tmpdir, ioassign_binary, obsconvert_binary, input_data, output_data):

    def create_ioassign_mock(self, script, binary, wrapper=""):
        # mock the create_ioassign method to avoid running the actual command
        print(f"Mocked create_ioassign called with script: {script}, binary: {binary}, wrapper: {wrapper}")

    #mocker.patch("tactus.odbtools.Odb1.create_ioassign", new=create_ioassign_mock)

    config = ParsedConfig(da_config, json_schema={})

    wdir = f"{tmpdir}/bator_test"
    os.makedirs(wdir, exist_ok=True)
    bator = BatorFromConfig(config, wdir, "synop", "local_synop")

    dummy_script = create_ioassign(tmpdir, "synop", 2)
    bator.create_ioassign(dummy_script, ioassign_binary, wrapper="/bin/bash")

    bator.run(obsconvert_binary, input_data, wrapper="echo obsconvert;")
    output_data = f"{tmpdir}/odb_archive"
    bator.archive(output_data)
