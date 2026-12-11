# Hardware notes and safety

This is the specification pin map, not confirmation of the physical rig.

| Function | GPIO |
|---|---:|
| PZEM UART2 RX/TX | 16 / 17 at 9600 baud |
| SSD1306 SDA/SCL, address 0x3C | 21 / 22 |
| Relay module IN | 26 |
| Green / blue / red LEDs | 32 / 33 / 25 |
| Button | `BUTTON_PIN`, default 27; actual pin unconfirmed |

Conceptual power path: AC mains → inline fuse → PZEM voltage tap and CT on the live conductor → relay → socket. CT clamps the live conductor only.

**Mains safety:** demonstrate mains only inside an enclosure with no exposed conductors, with an inline fuse and a second person present. Never work on live mains wiring. Confirm relay polarity and ratings against the actual board before use. Use an isolated, correctly rated supply.

## Known differences between the hardware documents (report Table 4.2)

| Item | Circuit diagram | Pin map / firmware | Action |
|---|---|---|---|
| Relay control pin | GPIO4 | GPIO26 (`RELAY_PIN` in the sketch) | Confirm on the rig; fix whichever is wrong |
| Meter UART | GPIO16 RX2 / GPIO17 TX2 | GPIO16 / 17, 9600 baud | Consistent |
| Current sensing | In-line L-IN / L-OUT | Wiring illustration shows a CT (100 A variant) | Confirm the PZEM-004T variant fitted |
| Logic levels | No level shifter drawn | ESP32 is 3.3 V, PZEM TTL side is 5 V | Measure PZEM TX; add a divider/level shifter if it reaches 5 V |

## PZEM-004T v3 registers (function 0x04, 9600 8N1)

| Address | Quantity | Decode |
|---|---|---|
| 0x0000 | Voltage | reg0 / 10 V |
| 0x0001–02 | Current | (reg2·65536 + reg1) / 1000 A |
| 0x0003–04 | Active power | (reg4·65536 + reg3) / 10 W |
| 0x0005–06 | Energy | reg6·65536 + reg5 Wh |
| 0x0007 | Frequency | reg7 / 10 Hz |
| 0x0008 | Power factor | reg8 / 100 |
| 0x0009 | Alarm | 0xFFFF = alarm |

Default protection limits (`config.example.h`): trip above 5 A or 1000 W, or outside 180–260 V. The trip latches until
reset, and a 0 V reading (failed read) is not treated as under-voltage.
