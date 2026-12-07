"""Marker representation and HTTP content negotiation shared by live and on-demand maps."""

import gzip
from dataclasses import dataclass

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, Response

MINIMUM_GZIP_BYTES = 1024


def encode_map(payload: dict | str) -> bytes:
    return JSONResponse(jsonable_encoder(payload)).body


def gzip_map(body: bytes) -> bytes:
    return gzip.compress(body, compresslevel=1, mtime=0)


def encoding_weights(header: str) -> dict[str, float]:
    weights = {}
    for item in header.split(","):
        coding, *parameters = item.lower().split(";")
        weight = 1.0
        for parameter in parameters:
            name, _, value = parameter.partition("=")
            if name.strip() == "q":
                try:
                    weight = float(value)
                except ValueError:
                    weight = 0.0
        if coding.strip():
            weights[coding.strip()] = weight if 0 <= weight <= 1 else 0.0
    return weights


@dataclass(frozen=True)
class MapRepresentation:
    plain: bytes
    compressed: bytes | None = None
    version: str | None = None

    def response(self, accept_encoding: str, if_none_match: str = "", age: int = 0) -> Response:
        weights = encoding_weights(accept_encoding)
        gzip_weight = weights.get("gzip", weights.get("*", 0))
        identity_weight = weights.get("identity", 0 if weights.get("*") == 0 else 1)
        headers = {"Vary": "Accept-Encoding"}
        if not gzip_weight and not identity_weight:
            return Response(status_code=406, headers=headers)
        if self.version:
            headers.update({"ETag": f'W/"{self.version}"', "Cache-Control": "private, no-cache",
                            "X-Map-Snapshot-Age": str(age)})
            tags = {tag.strip().removeprefix("W/") for tag in if_none_match.split(",")}
            if "*" in tags or f'"{self.version}"' in tags:
                return Response(status_code=304, headers=headers)
        if (gzip_weight and gzip_weight >= weights.get("identity", 0)
                and (len(self.plain) >= MINIMUM_GZIP_BYTES or not identity_weight)):
            headers["Content-Encoding"] = "gzip"
            return Response(self.compressed or gzip_map(self.plain), media_type="application/json",
                            headers=headers)
        return Response(self.plain, media_type="application/json", headers=headers)
