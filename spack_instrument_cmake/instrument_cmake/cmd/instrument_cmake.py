# Copyright 2013-2023 Lawrence Livermore National Security, LLC and other
# Spack Project Developers. See the top-level COPYRIGHT file for details.
#
# SPDX-License-Identifier: (Apache-2.0 OR MIT)

import argparse
import glob
import os
import json
import shutil

import spack
import spack.store
import spack.paths
from spack.util.environment import EnvironmentModifications
from spack.util.executable import Executable
from spack.spec import Spec
from spack import environment
from spack.llnl.util.tty import die


def setup_parser(subparser: argparse.ArgumentParser):
    instrument = subparser.add_argument_group("Instrument-CMake")
    instrument.add_argument(
        "specs",
        required=False,
        action="store",
        nargs=argparse.REMAINDER,
        help="specs to query for instrumentation"
    )


def instrument_specs(specs):
    cmake = spack.store.STORE.db.query_one("cmake")
    if not cmake:
        die("Cannot instrument CMake builds if there is no CMake... How did you get this far??")
    instrumentation_collection_base = os.path.join(spack.paths.user_cache_path, "instrument", "instrumentation", "v1")
    instrumentation_collection_site = os.path.join(instrumentation_collection_base, "data")
    instrumentation_collection_query_file = os.path.join(instrumentation_collection_base, "query", "query.json")
    instrumentation_json(instrumentation_collection_query_file)
    for spec in specs:
        meta_data_dir = os.path.join(spec.prefix, spack.store.STORE.layout.metadata_dir, "instrumentation")
        if not os.path.exists(meta_data_dir):
            continue
        for instrumentation_file in glob.glob(os.path.join(meta_data_dir, "**", "*.json")):
            shutil.copy2(instrumentation_file, instrumentation_collection_site)
    # collation is complete, now run ctest --collect-instrumentation
    env_mods = EnvironmentModifications()
    env_mods.set("CMAKE_CONFIG_DIR", os.path.join(spack.paths.user_cache_path, "instrument"))
    ctest = Executable(cmake.prefix.bin.ctest)
    ctest("--collect-instrumentation", os.path.join(spack.paths.user_cache_path, "instrument"), env=env_mods)


def instrument_environment(env: environment.Environment):
    cmake = env.matching_spec(Spec("cmake"))
    if not cmake:
        die("Cannot instrument an environment without CMake")
    if not env.has_view("default"):
        die("Cannot aggregate instrumentation without view")
    specs = env.concretized_specs()
    if not specs:
        die("Cannot produce instrumentation for an unconcretized environment")
    # iterate through specs and check for instrumentation data 
    # if found, collate snippets into central directory and run
    # ctest --collect-instrumentation
    instrumentation_build_dir = os.path.join(env.env_subdir_path, "instrument")
    instrumentation_collection_dir = os.path.join(instrumentation_build_dir, "instrumentation", "v1", "data")
    instrumentation_query_file = os.path.join(instrumentation_build_dir, "v1", "query", "query.json")
    instrumentation_json(instrumentation_query_file)
    os.makedirs(instrumentation_collection_dir, exist_ok=True)
    for _, spec in specs:
        spec_relative_instrumentation_path = os.path.join(env.views["default"].view().relative_metadata_dir_for_spec(spec), spack.store.STORE.layout.metadata_dir, "instrumentation")
        if not os.path.exists(spec_relative_instrumentation_path):
            # not a cmake based project, no instrumentation
            continue
        for instrumentation_file in glob.glob(os.path.join(spec_relative_instrumentation_path, "**", "*.json")):
            shutil.copy2(instrumentation_file, instrumentation_collection_dir)
    # collation is complete, now run ctest --collect-instrumentation
    env_mods = EnvironmentModifications()
    env_mods.set("CMAKE_CONFIG_DIR", instrumentation_build_dir)
    ctest = Executable(cmake.prefix.bin.ctest)
    ctest("--collect-instrumentation", instrumentation_build_dir, env=env_mods)


def instrumentation_json(path):
    query_dict = {}
    query_dict["version"] = 1
    query_dict["hooks"] = []
    query_dict["options"] = ["trace"]
    query_dict["callbacks"] = []
    with open(path, "w+", encoding="utf-8") as f:
        json.dump(query_dict, f)


def instrument_cmake(args):
    env = environment.active_environment()
    if not env and not args.specs:
        die("Cannot acquire instrumentation context, require active environment or specs")
    if args.specs:
        instrument_specs(args.specs)
    else:
        instrument_environment(env)
