# *****************************************************************************
#
# Copyright (c) 2019, the jupyter-fs authors.
#
# This file is part of the jupyter-fs library, distributed under the terms of
# the Apache License 2.0.  The full license can be found in the LICENSE file.
#

# for Coverage
from unittest.mock import MagicMock

import pytest
import tornado.web

from jupyterfs.extension import _load_jupyter_server_extension
from jupyterfs.metamanager import MetaManager, MetaManagerHandler


class TestExtension:
    def test_load_jupyter_server_extension(self):
        m = MagicMock()

        m.web_app.settings = {}
        m.contents_manager = MetaManager()
        m.web_app.settings["base_url"] = "/test"
        _load_jupyter_server_extension(m)

    @pytest.mark.asyncio
    async def test_get_handler(self):
        contents_manager = MetaManager()
        app = tornado.web.Application(contents_manager=contents_manager)
        m = MagicMock()
        h = MetaManagerHandler(app, m)
        h._transforms = []
        h.current_user = h._jupyter_current_user = "blerg"
        await h.get()


def test_shipped_server_config_enables_metamanager():
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "js" / "src" / "extension" / "jupyter_server_config.d" / "jupyterfs.json"
    server_app = json.loads(path.read_text())["ServerApp"]
    assert server_app["contents_manager_class"] == "jupyterfs.metamanager.MetaManager"
    assert server_app["jpserver_extensions"] == {"jupyterfs.extension": True}
