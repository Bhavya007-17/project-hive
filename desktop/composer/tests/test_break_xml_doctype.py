"""An XML file can hold parts of itself in its DOCTYPE: an entity (&moved;) or a value that an attribute has when it is not
written. ROS fills them in: launch_xml/parser.py (branch jazzy) reads with xml.etree.ElementTree, and that does both. A
rename that is left out without a word gives a topic the wrong name, so such a file is refused as a whole, with a gap."""

import os

import pytest

from .test_break_parse import facts_of

pytestmark = pytest.mark.skipif(not os.environ.get("BETTERLEAKS"), reason="BETTERLEAKS is not set: the programs were NOT read")
LAUNCH = "own/launch/own.launch.xml"
NODE = '<launch>\n  <node pkg="own" exec="own" name="own">\n    {}\n  </node>\n</launch>\n'
REMAP = "<remap from='cmd_vel' to='left/cmd_vel'/>"
BODY = '<robot name="own">\n  <link name="x"/>\n  <link name="y"/>\n  {}\n</robot>\n'
JOINT = "<joint name='a' type='fixed'><parent link='x'/><child link='y'/></joint>"
HIDDEN = {
    "a rename": (LAUNCH, f'<!DOCTYPE launch [<!ENTITY part "{REMAP}">]>\n' + NODE.format("&part;")),
    "a rename from another file": (LAUNCH, '<!DOCTYPE launch [<!ENTITY part SYSTEM "part.xml">]>\n' + NODE.format("&part;")),
    "a name that only another file knows": (LAUNCH, '<!DOCTYPE launch SYSTEM "own.dtd">\n'
                                           + NODE.format('<remap from="cmd_vel" to="&side;/cmd_vel"/>')),
    "a value that is not written": (LAUNCH, '<!DOCTYPE launch [<!ATTLIST node namespace CDATA "left">]>\n' + NODE.format("")),
    "a joint": ("own/urdf/own.urdf", f'<!DOCTYPE robot [<!ENTITY part "{JOINT}">]>\n' + BODY.format("&part;")),
}


@pytest.mark.parametrize("case", HIDDEN)
def test_a_file_with_parts_in_its_doctype_is_refused_and_said(tmp_path, case):
    name, text = HIDDEN[case]
    facts = facts_of({name: text}, tmp_path)
    assert not facts["launch_nodes"] and not [one for one in facts["facts"] if one.get("source", {}).get("file") == name]
    said = [one for one in facts["gaps"] if name in one["text"] and one["kind"] == "unreadable_source"]
    assert len(said) == 1 and "DOCTYPE" in said[0]["text"]


def test_the_signs_that_every_xml_file_knows_are_read(tmp_path):
    text = '<?xml version="1.0"?>\n<!-- &part; -->\n' + NODE.format('<remap from="cmd_vel" to="left&#47;cmd_vel"/>')
    [node] = facts_of({LAUNCH: text}, tmp_path)["launch_nodes"]
    assert [(one["from"], one["to"]) for one in node["renames"]] == [("cmd_vel", "left/cmd_vel")]
