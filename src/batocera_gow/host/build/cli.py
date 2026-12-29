"""Build complete pinned userspace with fresh attempts and immutable images."""

import argparse
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.host.build import stock
from batocera_gow.host.build.contracts import BuildError, PromotedBuildError
from batocera_gow.host.build.operation import Build
from batocera_gow.host.common import ProjectPaths, docker_command, isolated_environment
from batocera_gow.host.settings import HostSettings


class BuildArguments(argparse.Namespace):
    """Typed host command inputs, independent of build orchestration."""

    project_root: Path | None = None
    env_file: Path | None = None
    profile: str = "batocera-v43.1-generic"
    input_image: Path | None = None
    windows_support: Path | None = None
    parent_support: Path | None = None
    stock_base: bool = False
    builder_image: str | None = None
    stock_base_assembly: Path | None = None
    working_tree: bool = False


def main(argv: Sequence[str] | None = None) -> int:
    """Resolve command settings once and report nonsecret build failures."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument(
        "--profile",
        choices=("batocera-v43.1-generic", "batocera-v44-v3"),
    )
    parser.add_argument("--input-image", type=Path)
    parser.add_argument(
        "--windows-support",
        type=Path,
        help="Reuse a declared compiler export after PE/source/legal admission",
    )
    parser.add_argument(
        "--parent-support",
        type=Path,
        help="Reuse a declared native receiver compiler export after admission",
    )
    parser.add_argument(
        "--stock-base",
        action="store_true",
        help="Create/reuse only the selected complete verified stock base",
    )
    parser.add_argument(
        "--builder-image",
        help="Exact provisioned local toolchain image ID; required for --stock-base",
    )
    parser.add_argument(
        "--stock-base-assembly",
        type=Path,
        help="Explicit owned complete same-input extraction for stock-base recovery",
    )
    parser.add_argument(
        "--working-tree",
        action="store_true",
        help=(
            "Build current declared inputs locally, without Git mutation or publication"
        ),
    )
    arguments = BuildArguments()
    parser.parse_args(argv, namespace=arguments)
    try:
        settings = HostSettings.resolve(env_file=arguments.env_file)
        paths = ProjectPaths(arguments.project_root or Path.cwd())
        environment = isolated_environment(paths, settings.values)
        Path(environment["TMPDIR"]).mkdir(parents=True, exist_ok=True)
        Path(environment["XDG_CACHE_HOME"]).mkdir(parents=True, exist_ok=True)
        build = Build(
            paths=paths,
            docker=docker_command(settings.values),
            environment=environment,
            working_tree=arguments.working_tree,
            profile=arguments.profile,
            input_image=arguments.input_image,
            provisioned_builder=arguments.builder_image,
            windows_support=arguments.windows_support,
            parent_support=arguments.parent_support,
        )
        if arguments.stock_base:
            if not arguments.builder_image:
                parser.error("--stock-base requires --builder-image")
            local = stock.stock_base(
                build=build,
                builder=arguments.builder_image,
                assembly=arguments.stock_base_assembly,
            )
        else:
            if arguments.input_image is not None:
                parser.error("--input-image requires --stock-base")
            if arguments.stock_base_assembly is not None:
                parser.error("--stock-base-assembly requires --stock-base")
            local = build.execute()
    except PromotedBuildError as error:
        sys.stderr.write(str(error) + "\n")
        return 1
    except BuildError as error:
        sys.stderr.write(f"Build refused: {error}\n")
        return 1
    except (RuntimeError, ValueError, OSError, subprocess.CalledProcessError):
        sys.stderr.write(
            "Build refused: check declared inputs, configured resources "
            "and local build prerequisites\n"
        )
        return 1
    message = (
        "Verified stock base selected. Built "
        if arguments.stock_base
        else "Reused verified stock-base preservation proof. Built "
    )
    sys.stdout.write(message + local + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
