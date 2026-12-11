"""ODB tools"""

import os
import shutil

from .logs import logger
from .datetime_utils import as_datetime
from .tasks.batch import BatchJob
from .os_utils import tactusmakedirs
from .domain_utils import RotLambertDomainFromConfig
from .toolbox import FileManager


# namelists and constants
# fetch input data
# gpssol
# namflag
# bufr tables
# write_refdata_and_batormap
# create_ioassign
# IOAASSIGN
# Bator/Obsconvert


class Odb1Base():

    def __init__(
        self,
        odb_dir,
        odb_base,
        basetime,
        npools,
        macros=None
    ):
        self.odb_dir = odb_dir
        self.odb_base = odb_base
        self.npools = npools
        self.basetime = basetime
        if macros is None:
            macros = {
                "WDIR": self.odb_dir,
                "ODB_BASE": self.odb_base,
                "NPOOLS": str(self.npools),
                "YYYY": self.basetime.strftime("%Y"),
                "mm": self.basetime.strftime("%m"),
                "dd": self.basetime.strftime("%d"),
                "hh": self.basetime.strftime("%H"),
                "MM": self.basetime.strftime("%M"),
                "ss": self.basetime.strftime("%S"),
                "OBSTYPE": ""
            }
        self.macros = macros

    def substitute_val(self, var):
        """Substitute variables in a string using the ODB1 environment.

        Args:
            var (str): String with variables to substitute.

        Returns:
            str: String with variables substituted.
        """
        for macro in self.macros:
            var = var.replace(f"@{macro}@", self.macros[macro])
        return var

class Odb1BaseFromFiles(Odb1Base):

    def __init__(
        self,
        odb_dir,
        odb_base,
        basetime,
        npools,
    ):
        Odb1Base.__init__(
            self,
            odb_dir,
            odb_base,
            basetime,
            npools
        )



class Odb1(Odb1Base):

    def __init__(
        self,
        wdir,
        odb_base,
        basetime,
        npools,
        odb1_env,
        fmanager,
        obstype=None,
    ):
        if obstype is not None:
            odb_base = f"{odb_base}.{obstype}"
        Odb1Base.__init__(
            self,
            wdir,
            odb_base,
            basetime,
            npools
        )
        self.wrk = wdir
        self.fmanager = fmanager
        self.obstype = obstype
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
        os.makedirs(f"{self.odb_base}", exist_ok=True)

        # --- create IOASSIGN file ---
        # create_ioassign internally calls the `ioassign` binary so `.` must be on PATH.
        ioassign_path = os.path.dirname(binary)
        ioassign_env = self.rte.copy()
        env_path = ioassign_env.get("PATH", "")
        glob_path = os.environ.get("PATH", "")
        ioassign_env["PATH"] = f"{ioassign_path}{os.pathsep}" \
            f"{env_path}{os.pathsep}{glob_path}"

        print(ioassign_env)
        cmd = f"{script} -l{self.odb_base} -n{self.npools}"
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


    def run(self, binary, wrapper=""):

        rte = self.rte.copy()
        rte.update({
            "ODB_FEBINPATH": f"{binary}"
        })

        # Is this needed?
        with open("env_dump.sh", "w") as fh:
            for key, value in self.rte.items():
                fh.write(f'export {key}="{value}"\n')

        try:
            BatchJob(rte, wrapper=wrapper).run(f"{binary}")
        except RuntimeError as exc:
            logger.error("Bator: execution failed with error: {}", exc)
            raise


    def has_observations(self, ecma_dir):
        """True if any pool of *ecma_dir* holds a non-empty `hdr` table file.Collapse commentComment on line R20trygveasp commented on Dec 11, 2026 trygveaspon Dec 11, 2026PendingCollaboratorMore actionsSounds like a nice feature! Should be taken into my ODB1 object.ReactWrite a reply

        An ODB pool directory contains one file per table. When BATOR produces an
        empty database the pools carry only `desc` and `timeslot_index`, with no
        `hdr` at all — that is the condition this detects.

        Args:
            ecma_dir (str): Path to an ECMA.<obstype> subbase directory.

        Returns:
            bool: True if at least one pool has observation headers.

        """
        with os.scandir(ecma_dir) as entries:
            for entry in entries:
                if not entry.is_dir():
                    continue
                hdr = os.path.join(entry.path, "hdr")
                if os.path.isfile(hdr) and os.path.getsize(hdr) > 0:
                    return True
        return False


    def merge_bases(self, bases_to_merge, binaries, window_shift, window_len, wrapper=""):
        """Merge a list of successfully completed BATOR subbases into one ECMA ODB.

        """
        # Symlink tools from binary dict
        tools = ["shuffle", "merge_ioassign", "create_ioassign", "ioassign"]
        for tool in tools:
            try:
                binpath = binaries[tool]
            except KeyError:
                raise RuntimeError(f"merge_bases: missing binary for {tool}") from KeyError

            self.fmanager.input(
                binpath,
                tool,
                provider_id="symlink",
            )

        # --- collect available BATOR subbases for this stream ---
        found_bases = []

        for base in bases_to_merge:
            ecma_src = os.path.join(base.odb_dir, base.odb_base)
            print("OdbMerge: checking for subbase {}", ecma_src)
            if os.path.isdir(ecma_src):
                # Skip subbases with no observations inside the domain —
                # ECMA.dd is absent when BATOR produced an empty ODB.
                data_def = os.path.join(ecma_src, "ECMA.dd")
                if not os.path.isfile(data_def):
                    logger.info(
                        "OdbMerge: skipping empty subbase {} (no ECMA.dd)", data_def
                    )
                    continue
                # ECMA.dd alone is NOT a data-presence test: BATOR writes the
                # data-definition file even when every report was rejected,
                # leaving pools that hold only `desc` + `timeslot_index`.
                # Merging one yields pools whose `hdr` table has no backing
                # file, so `hdr.obstype` reads as NMDI/uninitialised memory
                # and rd_obs_boxes.F90 aborts the screening with
                # "GETDB(POSTPROC_OBS_BOXES): Some timeslot/obstype out of
                # range". Require a non-empty `hdr` in at least one pool.
                if not self.has_observations(ecma_src):
                    logger.warning(
                        "OdbMerge: skipping subbase {} — no hdr rows in any "
                        "pool (BATOR rejected every report; check its log)",
                        base.odb_base,
                    )
                    continue
                # If the ECMA subbase is missing, copy it from the source directory.
                base_dir = f"{self.wrk}/{base.odb_base}"
                if not os.path.isdir(base_dir):
                    shutil.copytree(base.odb_dir, base_dir)
                found_bases.append(base)

        if not found_bases:
            raise RuntimeError(
                f"OdbMerge: no BATOR subbases found"
            )

        with open("bases2merge", "w") as fh:
            fh.write("\n".join(b.odb_base for b in found_bases) + "\n")
        logger.info("OdbMerge: merging subbases: {}", found_bases)

        # --- run merge_ioassign then shuffle ---
        # merge_ioassign: combines IOASSIGN files from all subbases
        base_list = " ".join(f"-t {b.odb_base}" for b in found_bases)
        merge_cmd = f"./merge_ioassign -d {self.wrk} {base_list}"
        self.run(merge_cmd, wrapper=wrapper)

        # ficdate: window around basetime using config window parameters
        datemin = (self.basetime + window_shift).strftime("%Y%m%d%H%M%S")
        datemax = (
            self.basetime + window_shift + window_len
        ).strftime("%Y%m%d%H%M%S")
        with open("ficdate", "w") as fh:
            fh.write(f"{datemin}\n{datemax}\n")

        # -b1: BATOR always runs as a single process regardless of NPROC.
        # NPROC (= da.da_stream.nbpool for upper air) determines how many shuffle MPI
        # tasks srun launches, which sets the number of output pool files.
        shuffle_bin_cmd = f"./shuffle -iECMA -oECMA -b1 -a{self.npools}"
        self.run(shuffle_bin_cmd, wrapper=wrapper)

        if not os.path.isdir("ECMA"):
            raise RuntimeError("OdbMerge: shuffle did not produce an ECMA database.")

    def archive(self, archive_dir):
        """Archive the ECMA output directory to the Bator scratch area."""
        tactusmakedirs(archive_dir, exist_ok=True)
        archive_path = f"{archive_dir}/{self.out_base}"
        self.fmanager.output(self.out_base, archive_path)
        logger.info("Bator: archived {} to {}", self.out_base, archive_path)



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
        Odb1.__init__(
            self,
            wdir,
            odb_base,
            basetime,
            npools,
            odb1_env,
            fmanager,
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


class ObsConvert(Bator):
    """Run ObsConvert to convert ECMA ODB to other formats (e.g. BUFR, NetCDF)."""

    def __init__(self, config, wdir, obstype, local_name, odb_base="ECMA"):
        basetime = as_datetime(config["general.times.basetime"])
        nbpools = config.get("da.nbpool", 12)
        odb1_env = config.get("da.bator.odb1_env", {})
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
            fmanager
        )
