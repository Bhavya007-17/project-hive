# What the Executive expects to see after an action. It starts a check and never changes a fact.
# Attempt that should cause it, for example m12.r3.t6.a1.
string attempt_id
# For example box_17.
string subject
# List perception:property. Empty when a relation is expected.
string property
# List perception:relation. Empty when a property is expected.
string relation
# Expected word or other thing, for example mule-01/deck.
string value
# On the desktop's steady clock. After this the store stops waiting for it.
float64 valid_until_mono_s
