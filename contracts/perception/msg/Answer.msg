# Head of every answer of shared perception.
# List perception:answer_code. "ok" means done.
string code
# One plain sentence when code is not "ok", otherwise empty.
string sentence
# Mission the answer is about, for example m12. Empty when none is open.
string mission_id
# The map all poses in this answer belong to. The Executive compares it before a mission goes on.
string map_session
# Place of the newest log entry this answer has read.
uint64 store_version
# When the answer was made.
builtin_interfaces/Time answered_at
