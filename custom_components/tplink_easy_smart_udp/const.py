"""Constants for TP-Link Easy Smart switches over UDP."""

DOMAIN = "tplink_easy_smart_udp"

CONF_CYCLE_WAIT = "power_cycle_wait"
CONF_OFFER = "offer"
CONF_POLL_INTERVAL = "poll_interval"
CONF_SESSION = "session"
CONF_TABLES = "tables"

# Seconds.
DEFAULT_OPTIONS = {CONF_CYCLE_WAIT: 10, CONF_POLL_INTERVAL: 30}

# The protocol key TP-Link ships in every switch and in its own utility, as
# published by https://github.com/davidlukac/escp-go/blob/b1cdc4aefc0262572bda1e894aec94c850627653/internal/wire/crypto.go
PROTOCOL_KEY = (
    b"Ei2HNryt8ysSdRRI54XNQHBEbOIRqNjQgYxsTmuW3srSVRVFyLh8mwvhBLPFQph3"
    b"ecDMLnDtjDUdrUwt7oTsJuYl72hXESNiD6jFIQCtQN1unsmn3JXjeYwGJ55pqTkV"
    b"yN2OOm3vekF6G1LM4t3kiiG4lGwbxG4CG1s5Sli7gcINFBOLXQnPpsQNWDmPbOm7"
    b"4mE7eyR3L7tk8tUhI17FLKm11hrrd1ck74bMw3VYSK3X5RrDgXelewMU6o1tJ3iX"
)
