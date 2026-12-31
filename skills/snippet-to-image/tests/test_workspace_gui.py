import unittest

from workspace_case import WorkspaceCase
from test_gui_access import AccessGuiMixin
from test_gui_bigdata import BigdataGuiMixin
from test_gui_creative import CreativeGuiMixin
from test_gui_eclipse import EclipseGuiMixin
from test_gui_editors import EditorsGuiMixin
from test_gui_ensp import EnspGuiMixin
from test_gui_jupyter import JupyterGuiMixin
from test_gui_packet_tracer import PacketTracerGuiMixin
from test_gui_ssms import SsmsGuiMixin
from test_gui_vmware import VmwareGuiMixin
from test_gui_windows_client import WindowsClientGuiMixin
from test_gui_windows_server import WindowsServerGuiMixin
from test_gui_wireshark import WiresharkGuiMixin


class WindowsWorkspaces(WorkspaceCase, AccessGuiMixin, BigdataGuiMixin, CreativeGuiMixin, EclipseGuiMixin, EditorsGuiMixin, EnspGuiMixin, JupyterGuiMixin, PacketTracerGuiMixin, SsmsGuiMixin, VmwareGuiMixin, WindowsClientGuiMixin, WindowsServerGuiMixin, WiresharkGuiMixin, unittest.TestCase):
    pass
