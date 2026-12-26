# One entry of the change feed.
# Goes up by exactly 1. A gap means a missed entry: ask /hive/world/since.
uint64 seq
# Log entry that caused it. One entry can cause several changes, or none.
uint64 store_version
# Mission it belongs to.
string mission_id
# List perception:change_kind.
string kind
# List perception:changed_thing.
string thing
# Name of the thing: box_17, a plan id, a match id or a mission id.
string name
# The new fact when thing is "belief". Empty otherwise.
Belief belief
# When the store wrote it.
builtin_interfaces/Time stored_at
