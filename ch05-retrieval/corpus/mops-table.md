# Network Operations Reference

> **Constructed corpus.** These documents were written for Chapter 4 of
> *From Developer to AI Engineer*. They are not real operational
> procedures and should not be followed. Device names, commands, and
> policies are invented. The corpus contains deliberate retrieval
> traps, described in `corpus/README.md`.

---

## POL-001 — Maintenance Windows

Scheduled maintenance on production network devices is grouped into
three window classes. Window class is determined by device tier, not by
the size of the change.

Tier 1 devices are core routers and core switches. Tier 2 devices are
edge routers, aggregation switches, and route reflectors. Tier 3 devices
are access switches, out-of-band console servers, and lab equipment.

Changes to Tier 1 devices require a four-hour approved window, submitted
no later than ten business days before the change date. The window must
be approved by the change advisory board and by the on-call network
lead for the region. Changes to Tier 2 devices require a two-hour
window submitted five business days ahead. Tier 3 changes may be made
during the standing weekly window with no separate submission.

Emergency changes are exempt from the notice periods above. An
emergency change requires verbal approval from the on-call network lead
and a written record filed within twenty-four hours. Emergency changes
to Tier 1 devices still require a four-hour window to be reserved, but
the window may be reserved with one hour of notice rather than ten
business days.

---

## POL-002 — Device Naming

Device hostnames follow the pattern `<site>-<role><index>`. Site codes are three letters. Role codes are listed below:

| Role Code | Device Type |
|-----------|-------------|
| cr | core router |
| er | edge router |
| cs | core switch |
| as | access switch |
| rr | route reflector |

Examples: `mtl-cr01` is the first core router in Montreal. `tor-er03` is the third edge router in Toronto.

Loopback addressing is assigned from the management block and is not derived from the hostname. Do not infer a loopback address from a device name.

---

## POL-003 — Escalation (CURRENT)

Effective 2026-03-01. Supersedes POL-003-OLD.

Incidents are escalated by severity. Sev-1 incidents page the on-call
network engineer immediately through the paging system. If the page is
not acknowledged within ten minutes, the system pages the secondary
on-call. If the secondary does not acknowledge within ten minutes, the
network operations manager is paged.

Sev-2 incidents are assigned to the on-call queue and picked up during
business hours. Sev-3 incidents are queued without paging.

Do not escalate by direct message or email. The paging system is the
only channel that starts the acknowledgement clock.

---

## POL-003-OLD — Escalation (DEPRECATED)

Deprecated 2026-03-01. Retained for audit reference only. Do not follow.

Incidents are escalated by severity. Sev-1 incidents are escalated by
calling the network operations duty phone. If the duty phone is not
answered within five minutes, escalate by email to the network
operations distribution list and continue calling.

Sev-2 incidents are escalated by email. Sev-3 incidents are logged in
the ticket system with no escalation.

---

## MOP-014 — Line Card Replacement, Edge Router

### Scope

This procedure covers replacement of a failed line card in an edge
router. Applies to the NX-4200 platform only. For core router platforms
see MOP-021.

### Pre-checks

Confirm the card is showing as failed in the chassis inventory. Confirm
a spare card of the same part number is on site. Confirm the peer
device is carrying traffic and is not itself in a degraded state.

### Procedure

Drain traffic from the affected card before removal.

```
configure terminal
interface range te1/0/1 - te1/0/8
 shutdown
 exit
router bgp 64512
 neighbor 10.20.0.2 shutdown
end
write memory
```

Wait five minutes for BGP convergence. Confirm the peer has withdrawn
the routes before proceeding to physical removal.

Remove the card. Insert the replacement. Wait for the card to reach
`ok` state in the chassis inventory before restoring configuration.

### Rollback

If the replacement card does not reach `ok` state within ten minutes,
reseat once. If it still does not come up, reinstall the original card
and restore traffic using the reverse of the drain commands above.

### Notes

The NX-4200 does not support hot insertion on slot 0. Slot 0 requires
a chassis reload, which converts this into a Tier 2 four-hour change.

---

## MOP-021 — Line Card Replacement, Core Router

### Scope

This procedure covers replacement of a failed line card in a core
router. Applies to the CR-9000 platform only. For edge router platforms
see MOP-014.

### Pre-checks

Confirm the card is showing as failed in the chassis inventory. Confirm
a spare card of the same part number is on site. Confirm both peer
devices are carrying traffic and neither is in a degraded state.

### Procedure

Drain traffic from the affected card before removal.

```
configure terminal
interface range hu2/0/1 - hu2/0/4
 shutdown
 exit
router bgp 64500
 neighbor 10.10.0.2 shutdown
 neighbor 10.10.0.6 shutdown
end
commit
```

Wait ten minutes for BGP convergence. Convergence on this platform is
slower than on the edge platform because of the larger table size.
Confirm both peers have withdrawn the routes before proceeding to
physical removal.

Remove the card. Insert the replacement. Wait for the card to reach
`ok` state before restoring configuration.

### Rollback

If the replacement card does not reach `ok` state within fifteen
minutes, do not reseat. Reseating on this platform can reset the
fabric. Reinstall the original card and escalate.

### Notes

The CR-9000 supports hot insertion on all slots including slot 0.

---

## MOP-030 — BGP Session Reset

### Scope

Applies to all router platforms. Use when a BGP session is stuck in
`Active` or `Idle` and the underlying link is confirmed up.

### Pre-checks

Confirm the interface is up and the peer is reachable by ping from the
correct source interface. Confirm no prefix limit has been exceeded.
A session that has hit its prefix limit will not recover from a reset
until the limit is raised or the peer stops advertising.

### Procedure

Prefer a soft reset. A soft reset re-sends the routing table without
tearing down the session.

```
clear ip bgp 10.10.0.2 soft
```

If the session does not recover within two minutes, perform a hard
reset.

```
clear ip bgp 10.10.0.2
```

A hard reset tears down the TCP session and triggers a full route
withdrawal on both sides. On Tier 1 devices this is a Tier 1 change and
requires a window.

### Rollback

There is no rollback for a session reset. If the session does not
recover after a hard reset, escalate per POL-003.

---

## MOP-041 — Access Switch Firmware Upgrade

### Scope

Applies to the AS-2100 access switch platform. Tier 3 device, so the
standing weekly window applies.

### Pre-checks

Confirm the target firmware image is staged on the device and the
checksum matches the published value. Confirm the switch is not the
only path to any device. Confirm out-of-band console access is working
before starting, because the upgrade reboots the switch and in-band
access will be lost.

### Procedure

```
copy flash:as2100-4.7.2.bin system:boot
verify system:boot
reload in 5
```

The switch reboots and comes back on the new image. Total outage is
approximately four minutes.

### Rollback

The previous image remains in flash. To roll back, repeat the procedure
with the previous image filename and reload.

### Notes

Do not upgrade more than one switch in a redundant pair at a time.

---

## REF-050 — Chassis Inventory States

Cards in a chassis report one of five states.

`ok` — the card is present, powered, and passing traffic.
`init` — the card is powered and running diagnostics. Normal for up to
four minutes after insertion.
`failed` — the card has failed diagnostics or has an unrecoverable
hardware fault.
`mismatch` — the card is present but is not the part number the
configuration expects.
`absent` — no card detected in the slot.

A card in `mismatch` will not pass traffic. This is the most commonly
misdiagnosed state, because the card appears physically seated and the
LEDs are green.

---

## REF-051 — Out-of-Band Access

Every production site has a console server reachable on the management
network. Console servers are Tier 3 devices.

Console server hostnames follow the pattern `<site>-oob01`. Access is
by SSH to the console server followed by a port selection. Port
mappings are maintained in the site runbook, not in this document.

If the management network is unreachable, sites in the eastern region
have a cellular backup on the console server. Sites in the western
region do not.
