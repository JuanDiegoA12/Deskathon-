"""Operator-owned M05/M10 deployment for the ATS demonstration."""

import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

from timba.m05_runtime import TrustedDeployment
from timba.runtime.opencode_docker import DockerOpenCode
from timba.runtime.zen_price import ZeroPrice


def create_deployment() -> TrustedDeployment:
    from tests.acceptance.ats_probes import ats_probes

    if os.getenv("FREE_ONLY", "true") != "true" or Decimal(os.getenv("MAX_COST_USD", "0")) != 0:
        raise ValueError("El despliegue exige el presupuesto de USD 0.")
    checker = ZeroPrice()
    executor = DockerOpenCode(
        Path(os.environ["TIMBA_M05_ARTIFACT_ROOT"]),
        os.getenv("TIMBA_M05_OPENCODE_IMAGE") or os.environ["TIMBA_M05_DOCKER_IMAGE"],
        Path(os.environ["TIMBA_M05_OPENCODE_BINARY"]), os.environ["TIMBA_M05_OPENCODE_SHA256"],
    )
    executor.preflight()
    if not checker(os.getenv("OPENCODE_MODEL", "opencode/big-pickle")):
        raise ValueError("No se confirmó precio cero en el catálogo oficial.")
    return TrustedDeployment(isolated_execute=executor, free_model_check=checker, probes=ats_probes())


def create_app():
    """Load the synchronous transport and Docker preflight off Uvicorn's event loop."""
    from timba.api import create_default_app

    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(create_default_app).result()
