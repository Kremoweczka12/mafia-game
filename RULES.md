# Mafia Game – rules (v1)

Polish version: [RULES.pl.md](RULES.pl.md)

A turn-based territory game for several players. New York, the 1930s.

## Settings

The values below are defaults. When creating a room the host may change: the
income of each district, the price of a soldier, soldiers and cash at the start,
the penalty for holding no district and the turn limit.

## Families

Bonanno, Gambino, Genovese, Lucchese, Colombo.
Each starts with 30 soldiers and $0. Bots can run the free families.
The host (the room's creator) may play or just watch.

| Family | Colour |
|---|---|
| Bonanno | red |
| Gambino | blue |
| Genovese | green |
| Lucchese | yellow |
| Colombo | purple |

## Leaving the game

A player who clicks "Leave" hands the family to a bot for good. A player who
loses the connection (closed tab, no signal) is replaced by a bot after
60 seconds, but takes the family back on return. To return, just open the game
link again on the same phone in the same browser. Opening the game in a second
tab does not take the player away from the tab that works.

A player who is out only watches and cannot skip latecomers. If the host is out
or has been gone for more than 60 seconds, someone still playing takes over.
When nobody but watchers is left, turns stop and the disconnected player is
waited for 5 minutes.

In the lobby a disconnected player disappears after 2 minutes and frees the
family (if nobody is there, the room waits 10 minutes). The host can also remove
anyone with the "Remove" button.

## Map

A schematic map of New York with 5 districts. Each one is labelled with its name
and income and has the colour of the family that owns it (neutral: grey). The
owner's name is shown next to the colour.

## Districts

| District | Income per turn |
|---|---|
| Manhattan | $50 |
| Brooklyn | $45 |
| Queens | $40 |
| Bronx | $30 |
| Staten Island | $20 |

All districts are neutral at the start.

## Turn

Everyone decides at the same time and in secret:

- how many soldiers to recruit ($13 each; a recruit acts in the same turn),
- how many soldiers to send to which districts (you may keep a reserve).

A purchase is confirmed separately: the cash is taken at once and the soldiers
can be deployed straight away. It cannot be undone and stays even if the time
runs out. Other players see it only after the turn is resolved.

Before the start the host sets the time to decide: no limit, 30 s, 1 min,
1.5 min, 2 min, 3 min (default), 4 min, 5 min or 10 min. Whoever does not confirm
orders in time passes.

Resolution, once everyone has decided (or the time is up):

1. Recruitment.
2. Fights.
3. Districts change hands.
4. Income from owned districts.
5. Penalty: a family with no district loses 2 soldiers.
6. Families with no soldiers are eliminated.

## Turn report

After resolution everyone sees the report, printed as a newspaper. The new turn
starts when every living player clicks "Continue". The host may skip latecomers.
Before the start the host also sets the time to read: no limit, 15 s, 30 s,
1 min, 1.5 min, 2 min (default), 3 min, 4 min, 5 min or 10 min. After that the
report closes by itself and the time to decide starts over.

## Fights

- A fight happens when a district holds soldiers of at least two families.
- The strongest family wins and loses as many soldiers as the second one had.
  The others lose everyone they sent.
  Example: A 20, B 10, C 5 → A keeps 10, B 0, C 0.
- A tie between the strongest: everyone in the district dies, the owner does not
  change.

## Owning a district

A district belongs to a family and pays it until somebody else takes it over
(1 soldier is enough if nobody defends), even when it has no troops in it.
Districts of an eliminated family become neutral.

## End of the game

- The last family with soldiers wins.
- If all the remaining ones die in the same turn, or the turn limit is reached
  (default 10): more districts → more money → more soldiers → draw.
