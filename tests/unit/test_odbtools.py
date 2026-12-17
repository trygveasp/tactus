from logging import config
import os

import pytest

from tactus.datetime_utils import as_datetime, as_timedelta
from tactus.logs import logger
from tactus.odbtools import Odb1, Odb1BaseFromFiles
from tactus.tasks.base import ObsConvertFromConfig, BatorFromConfig
from tactus.toolbox import FileManager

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
    "macros": {
        "select": {
            "default": {
                "ODBCONVERTER": "obsconvert",
                "DA_CONST_DIR": "@WDIR@/const",
            }
        }
    },
    "pgd": {"one_decade": True},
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


@pytest.fixture(name="dummy_merge_script")
def fixture_dummy_merge_script(tmpdir):
    dummy_script = f"{tmpdir}/bin/merge_ioassign"
    os.makedirs(f"{tmpdir}/bin/", exist_ok=True)
    with open(dummy_script, mode="w", encoding="utf-8") as fhandler:
        fhandler.write("#!/bin/bash\n")
        fhandler.write("echo 'Mock merge_ioassign called'\n")
        fhandler.write("mkdir -p ECMA\n")
        fhandler.write('echo "dd" > ECMA/ECMA.dd\n')
        fhandler.write("mkdir -p ECMA/1\n")
        fhandler.write('echo "hdr" > ECMA/1/hdr\n')
    os.chmod(dummy_script, 0o755)
    return dummy_script


@pytest.fixture(name="dummy_shuffle_script")
def fixture_dummy_shuffle_script(tmpdir):
    dummy_script = f"{tmpdir}/bin/shuffle"
    os.makedirs(f"{tmpdir}/bin/", exist_ok=True)
    with open(dummy_script, mode="w", encoding="utf-8") as fhandler:
        fhandler.write("#!/bin/bash\n")
        fhandler.write("echo 'Mock shuffle called'\n")
    os.chmod(dummy_script, 0o755)
    return dummy_script


@pytest.fixture(name="obsconvert_binary")
def fixture_obsconvert_binary(tmpdir):
    dummy_binary = tmpdir + "/obsconvert.x"
    with open(dummy_binary, mode="w", encoding="utf-8") as fhandler:
        fhandler.write("#!/bin/bash\n")
        fhandler.write("echo 'Mock OBSCONVERT called'\n")
        fhandler.write("touch ECMA.synop\n")
        fhandler.write('echo "dd" > ECMA.synop/ECMA.dd\n')
        fhandler.write("mkdir -p ECMA.synop/1\n")
        fhandler.write('echo "hdr" > ECMA.synop/1/hdr\n')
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
                {"null": "param.cfg"},
                "null",
            ],
        }
    }
    return input_data


@pytest.fixture(name="output_data")
def fixture_output_data(tmpdir):
    return {
        "obs_ingest": {
            "path": f"{tmpdir}/odb_archive",
            "files": [
                {"": "param.cfg"},
                "ECMA.synop",
            ],
        }
    }


def test_bator(
    mocker,
    tmpdir,
    ioassign_binary,
    obsconvert_binary,
    input_data,
    output_data,
    default_config,
    dummy_merge_script,
    dummy_shuffle_script,
):

    def create_ioassign_mock(self, script, binary, wrapper=""):
        # mock the create_ioassign method to avoid running the actual command
        print(
            f"Mocked create_ioassign called with script: {script}, binary: {binary}, wrapper: {wrapper}"
        )

    # mocker.patch("tactus.odbtools.Odb1.create_ioassign", new=create_ioassign_mock)

    logger.enable("tactus")
    config = default_config
    config = config.copy(
        update={
            "general": {
                "times": {
                    "validtime": "2024-06-01T00:00:00Z",
                    "basetime": "2024-06-01T00:00:00Z",
                }
            }
        }
    )
    print(config["da"])
    print(config["da.odb1_env"])

    odb1_env = config["da.odb1_env"]
    wdir = f"{tmpdir}/bator_test"
    os.makedirs(wdir, exist_ok=True)
    bator = BatorFromConfig(config, wdir, "synop", "local_synop")

    dummy_script = create_ioassign(tmpdir, "synop", 2)
    bator.create_ioassign(dummy_script, ioassign_binary, wrapper="/bin/bash")

    bator.run(obsconvert_binary, input_data, wrapper="echo obsconvert;")
    output_data = f"{tmpdir}/odb_archive"
    bator.archive(output_data)

    basetime = as_datetime(config["general"]["times"]["basetime"])
    bator2 = Odb1BaseFromFiles(
        odb1_env,
        wdir=output_data,
        odb_base="ECMA.synop",
        basetime=basetime,
        npools=2,
    )

    fmanager = FileManager(config)

    wdir = f"{tmpdir}/merged_ecma_test"
    merged_ecma = Odb1(
        wdir=wdir,
        odb_base="ECMA",
        basetime=basetime,
        npools=2,
        odb1_env=config["da.odb1_env"],
        fmanager=fmanager,
    )
    window_shift = as_timedelta(config["da.upper_air.bator_window_shift"])
    window_len = as_timedelta(config["da.upper_air.bator_window_len"])
    binaries = {
        "obsconvert": obsconvert_binary,
        "ioassign": ioassign_binary,
        "shuffle": dummy_shuffle_script,
        "merge_ioassign": dummy_merge_script,
        "create_ioassign": dummy_script,
    }
    merged_ecma.merge_bases(
        [bator2], binaries, window_shift=window_shift, window_len=window_len
    )

    macros = config["macros.select.default"]
   
    wdir = f"{tmpdir}/merged_ecma_test"
    ecma = Odb1BaseFromFiles(
        odb1_env,
        wdir,
        "ECMA",
        basetime=basetime,
        npools=npools,
        fmanager=fmanager,
        macros=macros
    )

    # Copy the merged ECMA to CCMA
    ccma_dir = f"{tmpdir}/odb_ccma/"
    ecma.archive(f"{ccma_dir}/CCMA")

    wdir = f"{tmpdir}/odb_ccma"
    ecma = Odb1BaseFromFiles(
        odb1_env,
        wdir,
        "CCMA",
        basetime=basetime,
        npools=npools,
        fmanager=fmanager,
        macros=macros
    )

    # Run MASTERODB
