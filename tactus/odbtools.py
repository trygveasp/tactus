"""ODB tools"""

import os

from .logs import logger
from .datetime_utils import as_datetime
from .tasks.batch import BatchJob
from .os_utils import tactusmakedirs
from .domain_utils import RotLambertDomainFromConfig
from .toolbox import FileManager


arch_env = {
    'F_RECLUNIT': 'BYTE',
    'F_UFMTENDIAN': 'big',
    # "F_UFMTENDIAN": "big:10,33,50,54,81",
}

task_env = {
    'TO_ODB_ECMWF': '0',
    'EC_MEMINFO': '0',
    'EC_LINUX_TRBK': '1',
    'EC_MPI_ATEXIT': '0',
    'OMP_NUM_THREADS': '1',
    'MKL_DYNAMIC': 'FALSE',
    'DR_HOOK': '0',
    'DR_HOOK_SILENT': '1',
    'DR_HOOK_IGNORE_SIGNALS': '-1',
}

# namelists and constants
# fetch input data
# gpssol
# namflag
# bufr tables
# write_refdata_and_batormap
# create_ioassign
# IOAASSIGN
# Bator/Obsconvert



class Odb1():

    def __init__(
        self,
        wdir,
        odb_base,
        basetime,
        npools,
        odb1_env,
        obstype=None,
    ):
        self.wrk = wdir
        self.base = odb_base
        self.npools = npools
        self.obstype = obstype
        self.basetime = basetime
        odb_env = {}
        for key, val in odb1_env.items():
            odb_env[key.upper()] = self.substitute_val(str(val))
        self.rte = odb_env

    def create_ioassign(self, script, binary, wrapper=""):
        """Create IOASSIGN with script and IOASSIGN binary

        Args:
            script (str): Path to script that generates IOASSIGN file
            binary (str): Path to IOASSIGN binary
            wrapper (str, optional): Wrapper command to prepend. Defaults to "".

        Raises:
            RuntimeError: If IOASSIGN file is not created
        """
        # --- create ECMA output directory ---
        os.chdir(self.wrk)
        os.makedirs(f"{self.base}.{self.obstype}", exist_ok=True)

        # --- create IOASSIGN file ---
        # create_ioassign internally calls the `ioassign` binary so `.` must be on PATH.
        ioassign_path = os.path.dirname(binary)
        ioassign_env = self.rte.copy()
        env_path = ioassign_env.get("PATH", "")
        glob_path = os.environ.get("PATH", "")
        ioassign_env["PATH"] = f"{ioassign_path}{os.pathsep}" \
            f"{env_path}{os.pathsep}{glob_path}"

        print(ioassign_env)
        cmd = f"{script} -l{self.base} -n{self.npools}"
        try:
            BatchJob(ioassign_env, wrapper=wrapper).run(cmd)
        except RuntimeError as exc:
            raise RuntimeError(f"create_ioassign failed: {exc}") from exc

        ioassign_file = os.path.join(self.wrk, "IOASSIGN")
        if not os.path.isfile(ioassign_file):
            raise RuntimeError(
                f"create_ioassign returned 0 but IOASSIGN file not found at {ioassign_file}"
            )
        logger.info("Bator: IOASSIGN created at {}", ioassign_file)

    def substitute_val(self, var):
        """Substitute variables in a string using the ODB1 environment.

        Args:
            var (str): String with variables to substitute.
        
        Returns:
            str: String with variables substituted.
        """
        var = var.replace("@WDIR@", self.wrk)
        var = var.replace("@ODB_BASE@", self.base)
        var = var.replace("@OBSTYPE@", self.obstype)
        var = var.replace("@NPOOLS@", str(self.npools))
        var = var.replace("@YYYY@", self.basetime.strftime("%Y"))
        var = var.replace("@mm@", self.basetime.strftime("%m"))
        var = var.replace("@dd@", self.basetime.strftime("%d"))
        var = var.replace("@hh@", self.basetime.strftime("%H"))
        var = var.replace("@MM@", self.basetime.strftime("%M"))
        var = var.replace("@ss@", self.basetime.strftime("%S"))
        return var

    def run(self, binary, wrapper=""):

        rte = self.rte.copy()
        rte.update({
            "ODB_FEBINPATH": f"{binary}"
        })
        try:
            BatchJob(rte, wrapper=wrapper).run(f"{binary}")
        except RuntimeError as exc:
            logger.error("Bator: execution failed with error: {}", exc)
            raise


class Bator(Odb1):

    def __init__(
        self,
        obstype,
        wdir,
        odb_base,
        basetime,
        npools,
        odb1_env,
        local_name,
        fmanager,
        lamflag=True,
        domain=None,
        redzone=50.0,
        canzone=1500.0,
        stations=None
    ):
        self.lamflag = lamflag
        self.domain = domain
        self.redzone = redzone
        self.canzone = canzone
        self.stations = stations
        self.fmanager = fmanager
        Odb1.__init__(
            self,
            wdir,
            odb_base,
            basetime,
            npools,
            odb1_env,
            obstype=obstype
        )
        self.out_base = f"{odb_base}.{self.obstype}"
        self.write_gpssol_list()
        self.write_nam_lamflag()
        self.write_refdata_and_batormap(local_name)

    def write_gpssol_list(self):
        """Write list_gpssol from da.gpssol_stations config (may be empty)."""
        with open(f"{self.wrk}/list_gpssol", mode="w", encoding="utf-8") as fh:
            for s in self.stations:
                fh.write(f"{s}\n")

    def write_nam_lamflag(self):
        """Generate NAM_lamflag from domain config parameters.

        Computes SW corner via LCC projection so the ingestion binary can
        spatially filter observations to the model domain.
        """

        obs_flags = [
            ("LAIREP", True),
            ("LDRIBU", True),
            ("LPAOB", False),
            ("LPILOT", True),
            ("LRADAR", True),
            ("LSATEM", True),
            ("LSATOB", True),
            ("LSCATT", True),
            ("LSLIMB", True),
            ("LSYNOP", True),
            ("LTEMP", True),
        ]

        def _tf(v):
            return ".T." if v else ".F."

        lamflag = self.wrk + "/NAM_lamflag"
        with open(lamflag, mode="w", encoding="utf-8") as fh:
            fh.write("&NAMFCNT\n")
            fh.write("  LOBSONLY=.F.,\n")
            fh.write("/\n")
            fh.write("&NAMFGEOM\n")
            fh.write(f"  EFDELX={self.domain.xdx:.11G},\n")
            fh.write(f"  EFDELY={self.domain.xdy:.11G},\n")
            fh.write(f"  EFLAT0={self.domain.lat0:.13G},\n")
            fh.write(f"  EFLAT1={self.domain.lat1:.13G},\n")
            fh.write(f"  EFLATC={self.domain.latc:.13G},\n")
            fh.write(f"  EFLON0={self.domain.lon0:.13G},\n")
            fh.write(f"  EFLON1={self.domain.lon1:.13G},\n")
            fh.write(f"  EFLONC={self.domain.lonc:.13G},\n")
            fh.write("  LNEWGEOM=.T.,\n")
            fh.write("  LVAR=.T.,\n")
            fh.write("  NFDGUN=1,\n")
            fh.write(f"  NFDGUX={self.domain.nlat},\n")
            fh.write("  NFDLUN=1,\n")
            fh.write(f"  NFDLUX={self.domain.nlon},\n")
            fh.write(f"  REDZONE={self.redzone:.7G},\n")
            fh.write(f"  Z_CANZONE={self.canzone:.7G},\n")
            fh.write("/\n")
            fh.write("&NAMFOBS\n")
            for flag, val in obs_flags:
                fh.write(f"  {flag}={_tf(val)},\n")
            fh.write("/\n")
        logger.debug(
            "wrote NAM_lamflag for domain {} ({}x{} @ {}m, SW={:.4f},{:.4f})",
            self.domain.name,
            self.domain.nlon,
            self.domain.nlat,
            self.domain.xdx,
            self.domain.lat1,
            self.domain.lon1,
        )

    def write_refdata_and_batormap(self, local_name):
        """Write refdata and batormap files.

        Format is derived from the local_name prefix (e.g. "OBSOUL.synop" → "OBSOUL").
        """
        yyyy = self.basetime.strftime("%Y")
        mm = self.basetime.strftime("%m")
        dd = self.basetime.strftime("%d")
        rr = self.basetime.strftime("%H")
        fmt = local_name.split(".")[0].upper() if "." in local_name else ""

        bator_name = self.obstype
        print(self.obstype, bator_name)

        with open(f"{self.wrk}/refdata", mode="w", encoding="utf-8") as fh:
            fh.write(
                f"{self.obstype:<8} {fmt:<8} {bator_name:<16} {yyyy}{mm}{dd} {rr}\n"
            )
        with open(f"{self.wrk}/batormap", mode="w", encoding="utf-8") as fh:
            fh.write(
                f"{self.obstype:<8} {self.obstype:<8} {fmt:<8} {bator_name}\n"
            )

    def run(self, binary, input_data, wrapper=""):

        self.fmanager.input_data_iterator(input_data)
        Odb1.run(self, binary, wrapper=wrapper)

        # --- verify output ---
        ecma_out = f"ECMA.{self.obstype}"
        print(os.getcwd())
        if not os.path.isdir(ecma_out):
            logger.warning(
                "Bator did not produce {} — marking as complete with warning.",
                ecma_out,
            )

    def archive(self, archive_dir):
        """Archive the ECMA output directory to the Bator scratch area."""
        tactusmakedirs(archive_dir, exist_ok=True)
        archive_path = f"{archive_dir}/{self.out_base}"
        self.fmanager.output(self.out_base, archive_path)
        logger.info("Bator: archived {} to {}", self.out_base, archive_path)


class BatorFromConfig(Bator):
    """_summary_

    Args:
        Bator (_type_): _description_
    """
    def __init__(self, config, wdir, obstype, local_name, odb_base="ECMA"):

        basetime = as_datetime(config["general.times.basetime"])
        nbpools = config.get("da.nbpool", 12)
        odb1_env = config.get("da.bator.odb1_env", {})
        redzone = float(config.get("da.bator_redzone", 50.0))
        canzone = float(config.get("da.bator_canzone", 1500.0))
        domain = RotLambertDomainFromConfig(config)
        stations = config.get("da.gpssol_stations", [])
        fmanager = FileManager(config)

        Bator.__init__(
            self,
            obstype,
            wdir,
            odb_base,
            basetime,
            nbpools,
            odb1_env,
            local_name,
            fmanager,
            lamflag=True,
            domain=domain,
            redzone=redzone,
            canzone=canzone,
            stations=stations
        )
