#!/usr/bin/env python3
#
# Copyright (c) Dropbox, Inc.
#
# dropbox_test.py
# unit tests for Dropbox frontend script
#
# This file is part of nautilus-dropbox.
#
# nautilus-dropbox is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# nautilus-dropbox is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with nautilus-dropbox.  If not, see <http://www.gnu.org/licenses/>.
#

import json
import os
import shutil
import socket
import sys
import unittest

from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from unittest.mock import MagicMock, patch

spec = spec_from_loader("dropbox", SourceFileLoader("dropbox", "./dropbox"))
dropbox = module_from_spec(spec)
if spec.loader:
    spec.loader.exec_module(dropbox)


class TestDropbox(unittest.TestCase):
    # We have to use patch.object() here because we use some funky tricks to
    # import the `dropbox` module that regular patch() doesn't like.
    @patch.object(dropbox, "FatalVisibleError", create=True)
    def test_plat_fails_on_non_linux(self, fve_mock):
        sys.platform = "darwin"
        dropbox.plat()
        fve_mock.assert_called()

    def test_reroll_autostart_without_config_dir(self):
        os.listdir = MagicMock(return_value=[])
        os.makedirs = MagicMock()
        os.remove = MagicMock()
        dropbox.reroll_autostart(False)
        os.makedirs.assert_not_called()
        os.remove.assert_not_called()
        dropbox.reroll_autostart(True)
        os.makedirs.assert_not_called()
        os.remove.assert_not_called()

    @patch.object(os.path, "exists", return_value=False)
    def test_reroll_autostart_false(self, exists):
        os.listdir = MagicMock(return_value=[".config"])
        os.makedirs = MagicMock()
        os.remove = MagicMock()
        dropbox.reroll_autostart(False)
        os.makedirs.assert_not_called()
        os.remove.assert_not_called()
        exists.return_value = True
        dropbox.reroll_autostart(False)
        os.makedirs.assert_not_called()
        os.remove.assert_called_once()

    @patch.object(os.path, "exists", side_effect=[True, False])
    def test_reroll_autostart_true(self, _exists):
        os.listdir = MagicMock(return_value=[".config"])
        shutil.copyfile = MagicMock()
        os.makedirs = MagicMock()
        os.remove = MagicMock()
        dropbox.reroll_autostart(True)
        os.makedirs.assert_called_once()
        shutil.copyfile.assert_called_once()
        os.remove.assert_not_called()


class TestDropboxCommand(unittest.TestCase):
    class MockFile:
        def __init__(self):
            self.buf = ""

        def write(self, text):
            self.buf += text

        def writelines(self, texts):
            for text in texts:
                self.buf += text

    def setUp(self):
        # Set all mocks for DropboxCommand
        self.mock_socket = MagicMock()
        self.mock_file = TestDropboxCommand.MockFile()
        self.mock_socket.makefile = MagicMock(return_value=self.mock_file)
        socket.socket = MagicMock(return_value=self.mock_socket)

        # Create DropboxCommand with mocks
        self.cmd = dropbox.DropboxCommand()

        # Verify dropboxCommand constructor's behavior
        self.mock_socket.connect.assert_called_once()
        self.mock_socket.makefile.asssert_called_once()

        # Set common mocks for the command calls
        self.mock_ticker = MagicMock()
        dropbox.CommandTicker = self.mock_ticker

        # Set return ok - success for the default command response
        self.mock_file.readline = MagicMock(side_effect=["ok", "done"])

        self.mock_file.flush = MagicMock()
        self.mock_file.close = MagicMock()
        self.mock_socket.close = MagicMock()

    def tearDown(self):
        self.mock_file.flush.assert_called_once()

        # Verify DropboxCommand.close correctly close the file and the socket.
        self.cmd.close()
        self.mock_file.close.assert_called_once()
        self.mock_socket.close.assert_called_once()

    def test_command_without_param(self):
        self.cmd.get_dropbox_status()
        assert self.mock_file.buf == "get_dropbox_status\ndone\n"

    def test_command_with_params(self):
        kwargs = {
            "download_mode": "manual",
            "upload_mode": "manual",
            "download_limit": "640",
            "upload_limit": "128",
        }
        self.cmd.set_bandwidth_limits(**kwargs)
        assert self.mock_file.buf == (
            "set_bandwidth_limits\n"
            + "download_mode\tmanual\n"
            + "upload_mode\tmanual\n"
            + "download_limit\t640\n"
            + "upload_limit\t128\n"
            + "done\n"
        )

    def test_command_escapes_literal_backslashes(self):
        self.cmd.icon_overlay_file_status(path=r"/tmp/literal\n\t\\path")
        self.assertEqual(
            self.mock_file.buf,
            "icon_overlay_file_status\n"
            "path\t/tmp/literal\\\\n\\\\t\\\\\\\\path\n"
            "done\n",
        )

    def test_command_escapes_tabs_and_newlines(self):
        self.cmd.send_command(
            "command\tname\n", {"argument\tname\n": "value\twith\nbreaks"}
        )
        self.assertEqual(
            self.mock_file.buf,
            "command\\tname\\n\n"
            "argument\\tname\\n\tvalue\\twith\\nbreaks\n"
            "done\n",
        )

    def test_ignore_set_add_escapes_multiple_paths(self):
        self.cmd.ignore_set_add(
            paths=["/tmp/plain", r"/tmp/literal\n", "/tmp/tab\t"]
        )
        self.assertEqual(
            self.mock_file.buf,
            "ignore_set_add\n"
            "paths\t/tmp/plain\t/tmp/literal\\\\n\t/tmp/tab\\t\n"
            "done\n",
        )

    def test_command_unescapes_response_keys_and_values(self):
        self.mock_file.readline = MagicMock(
            side_effect=[
                "ok\n",
                "key\\tline\\n\\\\\tvalue\\tline\\n\\\\\\\\\n",
                "done\n",
            ]
        )

        self.assertEqual(
            self.cmd.get_dropbox_status(),
            {"key\tline\n\\": ["value\tline\n\\\\"]},
        )

    def test_get_ignore_set_unescapes_multiple_paths(self):
        self.mock_file.readline = MagicMock(
            side_effect=[
                "ok\n",
                "ignore_set\t/tmp/plain\t/tmp/literal\\\\n\t/tmp/part\\tline\\nname\n",
                "done\n",
            ]
        )

        self.assertEqual(
            self.cmd.get_ignore_set(),
            {
                "ignore_set": [
                    "/tmp/plain",
                    r"/tmp/literal\n",
                    "/tmp/part\tline\nname",
                ]
            },
        )

    def test_command_error(self):
        self.mock_file.readline = MagicMock(
            side_effect=["error", "command not available", "done"]
        )
        with self.assertRaises(dropbox.DropboxCommand.CommandError):
            self.cmd.get_dropbox_status()

    def test_command_unescapes_error_messages(self):
        self.mock_file.readline = MagicMock(
            side_effect=[
                "notok\n",
                "First\\tline\\nnext\n",
                "Bad path /tmp/literal\\\\t\\\\\\\\name\n",
                "done\n",
            ]
        )

        with self.assertRaises(dropbox.DropboxCommand.CommandError) as error:
            self.cmd.get_dropbox_status()

        self.assertEqual(
            str(error.exception),
            "First\tline\nnext\nBad path /tmp/literal\\t\\\\name",
        )

    def test_parse_json_value_decodes_socket_and_json_escapes(self):
        document = {
            "version": 1,
            "items": [
                {
                    "path": '/home/test/Dropbox/café\\t\tline\n"quote".txt',
                    "action": "edit",
                    "timestamp": 60,
                }
            ],
        }
        payload = json.dumps(
            document, ensure_ascii=False, separators=(",\t", ": ")
        )
        escaped_payload = payload.replace("\\", "\\\\").replace("\t", "\\t")
        self.mock_file.readline = MagicMock(
            side_effect=["ok\n", f"recents_json\t{escaped_payload}\n", "done\n"]
        )

        response = self.cmd.get_recently_changed()
        self.assertEqual(response, {"recents_json": [payload]})
        self.assertEqual(
            dropbox.parse_json_value(
                response, "recents_json", expected_version=1
            ),
            document,
        )
        self.assertEqual(self.mock_file.buf, "get_recently_changed\ndone\n")


class TestQuotaCommand(unittest.TestCase):
    @patch.object(dropbox, "console_print")
    @patch.object(dropbox, "DropboxCommand")
    def test_quota_json_option(self, command_socket, output):
        document = {"version": 1, "used_bytes": 1024, "limit_bytes": 2048}
        daemon = command_socket.return_value
        daemon.get_quota.return_value = {"quota_json": [json.dumps(document)]}

        self.assertEqual(dropbox.main(["quota", "--json"]), 0)

        daemon.get_quota.assert_called_once_with()
        output.assert_called_once()
        (payload,), kwargs = output.call_args
        self.assertEqual(kwargs, {})
        self.assertEqual(json.loads(payload), document)

    @patch.object(dropbox, "console_print")
    @patch.object(socket, "socket")
    def test_rejects_unsupported_json_version(self, command_socket, output):
        stream = command_socket.return_value.makefile.return_value
        stream.readline.side_effect = [
            "ok\n",
            'quota_json\t{"version":2,"used_bytes":1024,"limit_bytes":2048}\n',
            "done\n",
        ]

        self.assertEqual(dropbox.main(["quota", "--json"]), 1)

        output.assert_called_once_with(
            "Unsupported JSON response version 2.", f=sys.stderr
        )


class TestRecentlyChangedCommand(unittest.TestCase):
    @patch.object(dropbox, "console_print")
    @patch.object(dropbox, "DropboxCommand")
    def test_recentlychanged_json_option(self, command_socket, output):
        document = {
            "version": 1,
            "items": [
                {
                    "path": "/tmp/file.txt",
                    "action": "edit",
                    "timestamp": 60,
                }
            ],
        }
        daemon = command_socket.return_value
        daemon.get_recently_changed.return_value = {
            "recents_json": [json.dumps(document)]
        }

        self.assertEqual(dropbox.main(["recentlychanged", "--json"]), 0)

        daemon.get_recently_changed.assert_called_once_with()
        output.assert_called_once()
        (payload,), kwargs = output.call_args
        self.assertEqual(kwargs, {})
        self.assertEqual(json.loads(payload), document)

    @patch.object(dropbox, "console_print")
    @patch.object(socket, "socket")
    def test_rejects_unsupported_json_version(self, command_socket, output):
        stream = command_socket.return_value.makefile.return_value
        stream.readline.side_effect = [
            "ok\n",
            'recents_json\t{"version":2,"items":[]}\n',
            "done\n",
        ]

        self.assertEqual(dropbox.main(["recentlychanged", "--json"]), 1)

        output.assert_called_once_with(
            "Unsupported JSON response version 2.", f=sys.stderr
        )


if __name__ == "__main__":
    unittest.main()
