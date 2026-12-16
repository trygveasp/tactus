"""Obsconvert task — ODB subbase creation via the OBSCONVERT binary."""

import json

from ..config_parser import ConfigPaths
from ..logs import logger
from .obs_ingestion import OdbIngestionTask
from .base import ObsConvertFromConfig, Task


class Obsconvert(OdbIngestionTask):
    """Run OBSCONVERT for one observation type to produce an ECMA ODB subbase."""

    _BINARY_NAME = "obsconvert.x"
    _PARAM_CFG_NAME = "param_obsconvert.cfg"
    _LOG_TAG = "Obsconvert"
    _NLGEN_KEY = "obsconvert"


class ObsconvertNew(Task):
    """Run OBSCONVERT for SYNOP observations to produce an ECMA ODB subbase."""

    def __execute__(self):
        da_const_dir = self.platform.get_platform_value("da_const_dir")
        obstype = self.config.get("task.args.obstype", "")
        obstype = "synop2"
        local_name = "local_synop"
        output_data = f"{self.wrk}/ECMA.{obstype}"
        obsconvert_binary = self.get_binary("obsconvert.x")
        ioassign_binary = self.get_binary("IOASSIGN")

        # TODO: externalise this
        # Fetch static input data
        input_definition = ConfigPaths.path_from_subpath(
            self.platform.substitute("@CYCLE@/obs_process.json")
        )
        logger.info("Read data spec from: {}", input_definition)
        # self.platform.add_macro({"ODBCONVERTER": self._NLGEN_KEY})
        with open(input_definition, "r", encoding="utf-8") as f:
            input_data = json.load(f)

        obsconv = ObsConvertFromConfig(self.config, self.wdir, obstype, local_name)
        obsconv.create_ioassign("create_ioassign", ioassign_binary)
        obsconv.run(obsconvert_binary, input_data)
        obsconv.archive(output_data)
