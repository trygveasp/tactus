"""ODB tools"""

import os
import shutil

from .datetime_utils import as_datetime
from .domain_utils import RotLambertDomainFromConfig
from .logs import logger
from .os_utils import tactusmakedirs
from .tasks.batch import BatchJob


class Odb1Env:
    """ ODB1 environment class. """
    def __init__(self, odb1_env, odb_dir, odb_base, basetime, npools, macros=None):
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
                "OBSTYPE": "",
            }
        self.macros = macros
        odb_env = {}
        for key, val in odb1_env.items():
            odb_env[key.upper()] = self.substitute_val(str(val))
        self.rte = odb_env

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


class Odb1():
    """ODB1 base class with methods to create ODB1 from tools like BATOR and ObsConvert."""
    def __init__(
        self,
        wdir,
        odb_base,
        basetime,
        npools,
        odb1_env,
        fmanager,
        obstype=None,
        macros=None,
    ):
        if obstype is not None:
            odb_base = f"{odb_base}.{obstype}"

        self.wrk = wdir
        self.odb_base = odb_base
        self.basetime = basetime
        self.fmanager = fmanager
        self.obstype = obstype
        self.odb1_env = Odb1Env(odb1_env, wdir, odb_base, basetime, npools, macros=macros)
        self.npools = self.odb1_env.npools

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
        ioassign_env["PATH"] = (
            f"{ioassign_path}{os.pathsep}{env_path}{os.pathsep}{glob_path}"
        )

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

    def run_odb1_binary(self, binary, wrapper="", dump_env=True):
        """Run a binary with the ODB1 environment.

        Args:
            binary (str): Path to the binary to run.
            wrapper (str, optional): Wrapper command to prepend. Defaults to "".
            dump_env (bool, optional): Whether to dump the environment to a file. Defaults to True.

        Raises:
            RuntimeError: If the binary execution fails.
        """
        rte = self.rte.copy()
        rte.update({"ODB_FEBINPATH": f"{binary}"})

        # Is this needed?
        if dump_env:
            with open("env_dump.sh", mode="w", encoding="utf-8") as fh:
                for key, value in self.rte.items():
                    fh.write(f'export {key}="{value}"\n')

        try:
            BatchJob(rte, wrapper=wrapper).run(f"{binary}")
        except RuntimeError as exc:
            logger.error("{}: execution failed with error: {}", binary, exc)
            raise RuntimeError(f"{binary} execution failed: {exc}") from exc

    def run_script(self, cmd, wrapper=""):
        """Run a script with the ODB1 environment.

        Args:
            cmd (str): Command to run.
            wrapper (str, optional): Wrapper command to prepend. Defaults to "".
        
        Raises:
            RuntimeError: If the command execution fails.
        """
        try:
            BatchJob(self.rte, wrapper=wrapper).run(f"{cmd}")
        except RuntimeError as exc:
            logger.error("Script {}: execution failed with error: {}", cmd, exc)
            raise RuntimeError(f"Script {cmd} execution failed: {exc}") from exc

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

    def find_bases_to_merge(self, bases_to_merge):
        """Find available subbases to merge.

        Args:
            bases_to_merge (list): List of bases to merge.

        Raises:
            RuntimeError: If no subbases are found.

        Returns:
            list: List of found subbases.
        """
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
            raise RuntimeError("OdbMerge: no BATOR subbases found")
        return found_bases

    def merge_bases(self, bases_to_merge, binaries, window_shift, window_len, wrapper=""):
        """Merge a list of successfully completed subbases into one ECMA ODB."""
        # Symlink tools from binary dict
        # TODO: Do we need to symlink the binaries?
        tools = ["shuffle", "merge_ioassign", "create_ioassign", "ioassign"]
        for tool in tools:
            try:
                binpath = binaries[tool]
            except KeyError:
                raise RuntimeError(
                    f"merge_bases: missing binary for {tool}"
                ) from KeyError

            self.fmanager.input(
                binpath,
                tool,
                provider_id="symlink",
            )

        # --- collect available subbases for this stream ---
        found_bases = self.find_bases_to_merge(bases_to_merge)

        # Merge IOASSIGN files from the found subbases into one for the merged ECMA database.
        self.merge_ioassign(
            binary="./merge_ioassign", bases_to_merge=found_bases, wrapper=wrapper
        )

        # Shuffle the merged database.
        self.shuffle(
            binary="./shuffle",
            window_shift=window_shift,
            window_len=window_len,
            wrapper=wrapper,
        )

    def merge_ioassign(self, binary, bases_to_merge, wrapper=""):
        """Merge IOASSIGN files from a list of BATOR subbases into one.

        Args:
            binary (str): Path to the merge_ioassign binary.
            bases_to_merge (list): List of Bator objects to merge.
            wrapper (str, optional): Wrapper command to prepend. Defaults to "".
        """
        with open("bases2merge", mode="w", encoding="utf-8") as fh:
            fh.write("\n".join(b.odb_base for b in bases_to_merge) + "\n")
        logger.info("OdbMerge: merging subbases: {}", bases_to_merge)

        # --- run merge_ioassign ---
        base_list = " ".join(f"-t {b.odb_base}" for b in bases_to_merge)
        merge_cmd = f"{binary} -d {self.wrk} {base_list}"
        self.run_script(merge_cmd, wrapper=wrapper)

    def shuffle(
        self,
        binary,
        window_shift,
        window_len,
        wrapper="",
        input_base="ECMA",
        output_base="ECMA",
    ):
        """Shuffle the merged ECMA ODB into a single pool.

        Args:
            binary (str): Path to the shuffle binary.
            window_shift (timedelta): Time shift to apply to basetime for the shuffle window.
            window_len (timedelta): Length of the shuffle window.
            wrapper (str, optional): Wrapper command to prepend. Defaults to "".
        """
        # ficdate: window around basetime using config window parameters
        datemin = (self.basetime + window_shift).strftime("%Y%m%d%H%M%S")
        datemax = (self.basetime + window_shift + window_len).strftime("%Y%m%d%H%M%S")
        with open("ficdate", mode="w", encoding="utf-8") as fh:
            fh.write(f"{datemin}\n{datemax}\n")

        # -b1: BATOR always runs as a single process regardless of NPROC.
        # NPROC (= da.da_stream.nbpool for upper air) determines how many shuffle MPI
        # tasks srun launches, which sets the number of output pool files.
        cmd = f"{binary} -i{input_base} -o{output_base} -b1 -a{self.npools}"
        self.run_odb1_binary(cmd, wrapper=wrapper)

        if not os.path.isdir(output_base):
            raise RuntimeError(f"OdbMerge: shuffle did not produce an {output_base} database.")

    def archive(self, archive_dir):
        """Archive the ECMA output directory to the Bator scratch area."""
        tactusmakedirs(archive_dir, exist_ok=True)
        archive_path = f"{archive_dir}/{self.odb_base}"
        self.fmanager.output(self.odb_base, archive_path)
        logger.info("ODB1: archived {} to {}", self.odb_base, archive_path)


class Odb1BaseFromFiles(Odb1):
    """Creates an Odb1Env object from existing ODB1 files."""
    def __init__(
        self,
        odb1_env,
        odb_dir,
        odb_base,
        basetime,
        npools,
        fmanager,
        obstype=None,
        macros=None,
    ):
        Odb1.__init__(
            self,
            odb_dir,
            odb_base,
            basetime,
            npools,
            odb1_env,
            fmanager,
            obstype=obstype,
            macros=macros
        )


class Bator(Odb1):
    """Bator way of creating an ODB1 object."""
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
        stations=None,
        macros=None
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
            obstype=obstype,
            macros=macros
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
            fh.write(f"{self.obstype:<8} {fmt:<8} {bator_name:<16} {yyyy}{mm}{dd} {rr}\n")
        with open(f"{self.wrk}/batormap", mode="w", encoding="utf-8") as fh:
            fh.write(f"{self.obstype:<8} {self.obstype:<8} {fmt:<8} {bator_name}\n")

    def run_odb1_binary(self, binary, input_data, wrapper=""):

        self.fmanager.input_data_iterator(input_data)
        Odb1.run_odb1_binary(self, binary, wrapper=wrapper)

        # --- verify output ---
        ecma_out = f"ECMA.{self.obstype}"
        print(os.getcwd())
        if not os.path.isdir(ecma_out):
            logger.warning(
                "Bator did not produce {} — marking as complete with warning.",
                ecma_out,
            )


class ObsConvert(Bator):
    """Run ObsConvert to convert observations into ODB1 format. For now this is similar to Bator, but may diverge in the future."""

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
            stations=None,
            macros=None
    ):

        Bator.__init__(
            self,
            obstype,
            wdir,
            odb_base,
            basetime,
            npools,
            odb1_env,
            local_name,
            fmanager,
            lamflag=lamflag,
            domain=domain,
            redzone=redzone,
            canzone=canzone,
            stations=stations,
            macros=macros,
        )
