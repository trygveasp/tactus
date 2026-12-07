"""Utility for domain handling."""

import pyproj
from typing import Any, Dict


def get_domain(config) -> Dict[str, Any]:
    """Read and return domain data.

    Args:
        config (ParsedConfig): Configuration from which we get the domain data
    Returns:
        Dictionary containing the domain
    """
    # Get domain specs
    return {
        "nlon": config["domain.nimax"],
        "nlat": config["domain.njmax"],
        "latc": config["domain.xlatcen"],
        "lonc": config["domain.xloncen"],
        "lat0": config["domain.xlat0"],
        "lon0": config["domain.xlon0"],
        "xdx": config["domain.xdx"],
        "xdy": config["domain.xdy"],
        "gsize": config["domain.xdx"],
    }



class RotLambertDomain():

    def __init__(self, domain):
        self.name = domain["name"]
        self.nlon = domain["nimax"]
        self.nlat = domain["njmax"]
        self.latc = float(domain["xlatcen"])
        self.lonc = float(domain["xloncen"])
        self.nlon = domain["nimax"]
        self.nlat = domain["njmax"]
        self.xdx = float(domain["xdx"])
        self.xdy = float(domain["xdy"])

        lat0_raw = domain.get("xlat0", "")
        lon0_raw = domain.get("xlon0", "")
        self.lat0 = float(lat0_raw) if lat0_raw else self.latc
        self.lon0 = float(lon0_raw) if lon0_raw else self.lonc

        proj = pyproj.CRS.from_string(
            f"+proj=lcc +lat_0={self.lat0} +lon_0={self.lon0} "
            f"+lat_1={self.lat0} +lat_2={self.lat0} +units=m +no_defs +R=6371000.0"
        )
        wgs84 = pyproj.CRS.from_string("EPSG:4326")
        to_proj = pyproj.Transformer.from_crs(wgs84, proj, always_xy=True)
        to_geo = pyproj.Transformer.from_crs(proj, wgs84, always_xy=True)

        self.xc, self.yc = to_proj.transform(self.lonc, self.latc)
        x_sw = self.xc - 0.5 * (self.nlon - 1) * self.xdx
        y_sw = self.yc - 0.5 * (self.nlat - 1) * self.xdy
        self.lon1, self.lat1 = to_geo.transform(x_sw, y_sw)


class RotLambertDomainFromConfig(RotLambertDomain):

    def __init__(self, config):
        domain = {
            "name": config["domain.name"],
            "nimax": config["domain.nimax"],
            "njmax": config["domain.njmax"],
            "xlatcen": config["domain.xlatcen"],
            "xloncen": config["domain.xloncen"],
            "xdx": config["domain.xdx"],
            "xdy": config["domain.xdy"],
            "xlat0": config.get("domain.xlat0", ""),
            "xlon0": config.get("domain.xlon0", ""),
        }
        RotLambertDomain.__init__(self, domain)
