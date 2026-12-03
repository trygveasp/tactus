from tactus.config_parser import ParsedConfig
from tactus.odbtools import BatorFromConfig


da_config = {
    "general": {
        "times": {
            "basetime": "2024-06-01T00:00:00Z",
        }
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
                "to_odb_ecmwf": 0,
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
    }
}


def test_bator():

    config = ParsedConfig(da_config, json_schema={})

    bator = BatorFromConfig(config, "synop")
    
