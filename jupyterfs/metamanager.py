# *****************************************************************************
#
# Copyright (c) 2019, the jupyter-fs authors.
#
# This file is part of the jupyter-fs library, distributed under the terms of
# the Apache License 2.0.  The full license can be found in the LICENSE file.
#
import json
import re
import unicodedata
from hashlib import md5

from jupyter_server.base.handlers import APIHandler
from jupyter_server.services.contents.manager import (
    AsyncContentsManager,
    ContentsManager,
)
from tornado import web
from traitlets import default

from .auth import substituteAsk, substituteEnv, substituteNone
from .config import JupyterFs as JupyterFsConfig
from .manager import FileSystemLoadError, FSManager, FSSpecManager
from .pathutils import (
    path_first_arg,
    path_kwarg,
    path_old_new,
    path_second_arg,
)

__all__ = (
    "MetaManager",
    "MetaManagerHandler",
    "SyncMetaManager",
)


class MetaManagerShared:
    copy_pat = re.compile(r"\-Copy\d*\.")

    @default("files_handler_params")
    def _files_handler_params_default(self):
        return {"path": self.root_dir}

    def __init__(self, pyfs_kw=None, fsspec_kw=None, **kwargs):
        super().__init__(**kwargs)
        self._jupyterfsConfig = JupyterFsConfig(config=self.config)

        self._kwargs = kwargs

        self.resources = []
        self._default_root_manager = self._jupyterfsConfig.root_manager_class(**self._kwargs)
        self._managers = {
            "": self._default_root_manager,
        }

        # copy kwargs to pyfs_kw, removing kwargs not relevant to pyfs
        self._pyfs_kw = pyfs_kw or {}
        self._fsspec_kw = fsspec_kw or {}
        self.initResource(*self._jupyterfsConfig.resources)

    def initResource(self, *resources, options=None):
        """initialize one or more (name, url) tuple representing a PyFilesystem resource specification"""
        # handle options
        if options is None:
            options = {}
        cache = options.get("cache", True)
        verbose = options.get("verbose", False)

        self.resources = []
        managers = {
            "": self._default_root_manager,
        }

        for resource in resources:
            # server side resources don't have a default 'auth' key
            if "auth" not in resource or resource["auth"] not in ("ask", "env", "none"):
                self.log.warning("Resource %r missing 'auth' key, defaulting to 'ask'", resource)
                resource["auth"] = "ask"
            if "type" not in resource or resource["type"] not in ("pyfs", "fsspec"):
                resource["type"] = "fsspec"
                self.log.warning("Resource %r missing 'type' key, defaulting to 'fsspec'", resource)

            if resource.get("kwargs", None) and isinstance(resource["kwargs"], str):
                try:
                    resource["kwargs"] = json.loads(resource["kwargs"])
                except json.JSONDecodeError:
                    self.log.warning("Resource %r has invalid kwargs, defaulting to '{}'", resource)
                    resource["kwargs"] = {}

            # get deterministic hash of PyFilesystem url
            _hash = md5((resource["url"] + resource["type"]).encode("utf-8")).hexdigest()[:8]
            init = False
            missingTokens = None
            errors = []

            if _hash in self._managers and cache:
                # reuse existing cm
                managers[_hash] = self._managers[_hash]
                init = True
            elif _hash in managers and cache:
                # don't add redundant cm
                init = True
            else:
                if resource["auth"] == "ask":
                    urlSubbed, missingTokens = substituteAsk(resource)
                elif resource["auth"] == "env":
                    urlSubbed, missingTokens = substituteEnv(resource)
                else:
                    urlSubbed, missingTokens = substituteNone(resource)

                if missingTokens:
                    # skip trying to init any resource with missing info
                    _hash = "_NOT_INIT"
                    init = False
                else:
                    # create new cm
                    default_writable = resource.get("defaultWritable", True)
                    try:
                        if resource["type"] == "pyfs":
                            manager_type = FSManager
                        elif resource["type"] == "fsspec":
                            manager_type = FSSpecManager
                        else:
                            # Ensure we don't use manager_type from previous loop iteration
                            raise FileSystemLoadError(f"Unrecognized filesystem type {resource['type']!r}")

                        managers[_hash] = manager_type.create(
                            urlSubbed,
                            default_writable=default_writable,
                            parent=self,
                            **{
                                **self._pyfs_kw,
                                **resource.get("kwargs", {}),
                            },
                        )
                        init = True
                    except FileSystemLoadError as e:
                        self.log.exception(
                            "Failed to create manager for resource %r",
                            resource.get("name"),
                        )
                        errors.append(str(e))
                    except ImportError as e:
                        self.log.exception(
                            "Missing dependencies to create manager for resource %r",
                            resource.get("name"),
                        )
                        errors.append(str(e))

            # assemble resource from spec + hash
            newResource = {}
            newResource.update(resource)
            newResource.update({"drive": _hash, "init": init})
            if self._jupyterfsConfig.surface_init_errors:
                newResource["errors"] = errors
            if missingTokens is not None:
                newResource["missingTokens"] = missingTokens

            if "tokenDict" in newResource:
                # sanity check: tokenDict should not make the round trip
                raise ValueError("tokenDict not removed from resource by initResource")

            self.resources.append(newResource)

        # replace existing contents managers with new
        self._managers = managers

        if verbose:
            print(f"jupyter-fs initialized: {len(self.resources)} file system resources, {len(self._managers)} managers")

        return self.resources

    @property
    def root_manager(self):
        # in jlab, the root drive prefix is blank
        return self._managers.get("")

    @property
    def root_dir(self):
        return self.root_manager.root_dir

    is_hidden = path_first_arg("is_hidden", False, sync=True)
    dir_exists = path_first_arg("dir_exists", False, sync=True)
    file_exists = path_kwarg("file_exists", "", False, sync=True)
    exists = path_first_arg("exists", False, sync=True)

    save = path_second_arg("save", "model", True, sync=True)
    rename = path_old_new("rename", False, sync=True)

    get = path_first_arg("get", True, sync=True)
    delete = path_first_arg("delete", False, sync=True)

    get_kernel_path = path_first_arg("get_kernel_path", False, sync=True)

    create_checkpoint = path_first_arg("create_checkpoint", False, sync=True)
    list_checkpoints = path_first_arg("list_checkpoints", False, sync=True)
    restore_checkpoint = path_second_arg("restore_checkpoint", "checkpoint_id", False, sync=True)
    delete_checkpoint = path_second_arg("delete_checkpoint", "checkpoint_id", False, sync=True)


class SyncMetaManager(MetaManagerShared, ContentsManager): ...


class MetaManager(MetaManagerShared, AsyncContentsManager):
    is_hidden = path_first_arg("is_hidden", False, sync=False)
    dir_exists = path_first_arg("dir_exists", False, sync=False)
    file_exists = path_kwarg("file_exists", "", False, sync=False)
    exists = path_first_arg("exists", False, sync=False)

    save = path_second_arg("save", "model", True, sync=False)
    rename = path_old_new("rename", False, sync=False)

    get = path_first_arg("get", True, sync=False)
    delete = path_first_arg("delete", False, sync=False)

    get_kernel_path = path_first_arg("get_kernel_path", False, sync=True)

    create_checkpoint = path_first_arg("create_checkpoint", False, sync=False)
    list_checkpoints = path_first_arg("list_checkpoints", False, sync=False)
    restore_checkpoint = path_second_arg("restore_checkpoint", "checkpoint_id", False, sync=False)
    delete_checkpoint = path_second_arg("delete_checkpoint", "checkpoint_id", False, sync=False)


def _valid_resource_name(name):
    if not isinstance(name, str):
        return False

    # Allow combining marks as part of a letter, but not on their own.
    after_letter = False
    for char in name:
        if after_letter and unicodedata.category(char) in ("Mn", "Mc"):
            continue
        if not char.isalnum() and char not in " -_":
            return False
        after_letter = char.isalpha()
    return True


class MetaManagerHandler(APIHandler):
    _jupyterfsConfig = None

    @property
    def fsconfig(self):
        # TODO: This pattern will not pick up changes to config after this!
        if self._jupyterfsConfig is None:
            self._jupyterfsConfig = JupyterFsConfig(config=self.config)

        return self._jupyterfsConfig

    def _validate_resource(self, resource):
        if not isinstance(resource, dict):
            raise web.HTTPError(400, "Resources must be a list of dicts")

        if not _valid_resource_name(resource.get("name", "")):
            self.log.warning("Resource names may contain only letters, numbers, spaces, dashes and underscores")
            return False

        if self.fsconfig.resource_validators:
            for validator in self.fsconfig.resource_validators:
                if re.fullmatch(validator, resource["url"]) is not None:
                    break
            else:
                self.log.warning(
                    "Resource failed validation: %r vs %r",
                    resource["url"],
                    self.fsconfig.resource_validators,
                )
                return False
        return True

    @web.authenticated
    async def get(self):
        """Returns all the available contents manager prefixes

        e.g. if the contents manager configuration is something like:
        {
            "file": LargeFileContentsManager,
            "s3": S3ContentsManager,
            "samba": SambaContentsManager
        }

        the result here will be:
        ["file", "s3", "samba"]

        which will allow the frontent to instantiate 3 new filetrees, one
        for each of the available contents managers.
        """
        self.finish(json.dumps(self.contents_manager.resources))

    @web.authenticated
    async def post(self):
        # will be a list of resource dicts
        body = self.get_json_body()
        options = body["options"]

        if not self.fsconfig.allow_user_resources:
            if body["resources"]:
                self.log.warning("User not allowed to configure resources, ignoring")
            resources = self.fsconfig.resources
        else:
            client_resources = body["resources"]
            valid_resources = list(filter(self._validate_resource, client_resources))
            if options.get("_addServerside"):
                resources = [*self.fsconfig.resources, *valid_resources]
            else:
                resources = valid_resources

        for resource in resources:
            if not isinstance(resource, dict):
                raise web.HTTPError(400, f"Resources must be a list of dicts, got: {resource}")

        self.finish(json.dumps(self.contents_manager.initResource(*resources, options=options)))
