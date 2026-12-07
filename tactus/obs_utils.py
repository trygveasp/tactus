"""Observation handling support classes."""
from collections.abc import Mapping

from tactus.datetime_utils import as_timedelta
from tactus.logs import logger


class Observations:
    """Observation class."""

    def __init__(self, config, da_stream="surface"):
        """Construct object.

        Args:
            config (ParsedConfig): Configuration
            da_stream (str): DA stream type (surface/upper_air)
        """
        self.family = config.get("task.args.da_stream", da_stream)
        logger.info("da_stream:{}", self.family)
        da_config = f"da.{self.family}"

        self.obs_types = config.get(f"{da_config}.obs_types")

        # Providers
        self.obs_provider = config.get("da.obs_provider", "None.")
        all_providers = config.get("da.providers", {})

        if self.obs_provider not in all_providers:
            logger.warning(
                "ObsPrep: obs_provider '{}' not defined in da.providers — "
                "no obs sources will be found; add a [da.providers.{}] block.",
                self.obs_provider,
                self.obs_provider,
            )
            self.provider = {}
        else:
            self.provider = all_providers[self.obs_provider]

        # New schema: obstypes nested under provider. Old schema: direct keys.
        self.obstypes = self.provider.get("obstypes") or self.provider

        # Time control
        self.bator_nbslot = config.get(f"{da_config}.bator_nbslot", 1)
        self.bator_window_len = as_timedelta(
            config.get(f"{da_config}.bator_window_len", "PT3H")
        )
        self.bator_window_shift = as_timedelta(
            config.get(f"{da_config}.bator_window_shift", "-PT90M")
        )
        self.bator_slot_len = as_timedelta(
            config.get(f"{da_config}.bator_slot_len", "PT0H")
        )
        self.bator_center_len = as_timedelta(
            config.get(f"{da_config}.bator_center_len", "PT0H")
        )

        self.nbpool = config.get(f"{da_config}.nbpool")

        self.obs_step = as_timedelta(
            self.provider.get("obs_step", config.get("da.obs_step", "PT0H"))
        )


def odb_io_env(config, nbpool):
    """Build the ODB I/O environment settings from config.

    Config keys (all optional, under ``da``):
        odb_io_method   : ODB I/O method (default 4)
        odb_io_filesize : file size in MB (default 128)
        odb_io_grpsize  : pools per group (default: this stream's pool count)

    Args:
        config (ParsedConfig): Experiment configuration.
        nbpool (int): Pool count for this stream; the default group size.

    Returns:
        dict: Environment variables as strings, ready to merge into ``rte``.

    """
    return {
        "ODB_IO_METHOD": str(config.get("da.odb_io_method", 4)),
        "ODB_IO_FILESIZE": str(config.get("da.odb_io_filesize", 128)),
        "ODB_IO_GRPSIZE": str(config.get("da.odb_io_grpsize", nbpool)),
    }


def stage_obs(self, obs, obstype, obsprep_dir, basetime):
    """Link the obs file from ObsPrep into the work dir.
    Returns the local filename on success, None if no file is available.
    """
    # New schema: obstypes nested. Old schema: direct keys under provider.
    obstypes = obs.provider.get("obstypes") or obs.provider
    spec = obstypes.get(obstype)
    if not isinstance(spec, Mapping):
        logger.info(
            "no provider entry for obstype '{}' — skipping.",
            obstype,
        )
        return None

    fmt = spec.get("format", "")
    local_name = (
        f"{fmt}.{obstype}" if fmt else spec.get("local_name", obstype)
    )
    src = os.path.join(obsprep_dir, local_name)
    if not os.path.isfile(src):
        logger.info(
            "{}: no obs file '{}' in obsprep dir for obstype '{}' — skipping.",
            local_name,
            self.obstype,
        )
        return None

    if not os.path.lexists(local_name):
        if local_name.startswith("OBSOUL."):
            copy_obsoul_fixed_header(src, local_name, basetime)
        else:
            os.symlink(src, local_name)
    logger.debug("{}: staged {} -> {}", self._LOG_TAG, src, local_name)
    return local_name


def copy_obsoul_fixed_header(src, local_name, basetime):
    """Copy OBSOUL file rewriting the header time to 6-digit HHMMSS format.
    Some providers write only a 2-digit HH (e.g. "    20250209          00")
    which causes the ingestion binary to abort with "OBsoul incohhect".
    """
    hhmmss = basetime.strftime("%H") + "0000"
    yyyymmdd = basetime.strftime("%Y%m%d")
    cohhect_header = f"    {yyyymmdd}\t{hhmmss}\n"
    with open(src, mode="r", encoding="utf-8") as fin, \
            open(local_name, mode="w", encoding="utf-8") as fout:

        fin.readline()  # discard original header
        fout.write(cohhect_header)
        for line in fin:
            fout.write(line)
    logger.debug("copied {} with fixed OBSOUL header", local_name)
