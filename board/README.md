# A0 station bench

Use [a0.toml](a0.toml) to check wiring assignments before schematic review. Python 3.11 or newer and the repository files are sufficient for the checker. Run from the repository root.

```sh
python3 board/check.py
python3 board/check.py --csv
```

The second command also writes a pad-ordered cross-reference to the ignored file `build/a0-nets.csv`. Both commands run offline without opening a serial port, programming hardware or transmitting RF. With the development dependencies installed, run `python3 -m pytest tests/unit/test_board.py` to compare the sizes and timers with the station simulator.

## Read the profile

- Each signal row gives the processor GPIO, **U1 LQFP64 pad**, alternate function, direction at U1 and destinations. For example, `USART6_TX` on PC6, pad 37, reaches **module** U4 pad 9, its RX input. `DNP` identifies an unpopulated channel. The direction describes the allocated function even on disabled channels. `io-od` allows bidirectional open-drain operation.
- Destination names identify the logical ends of a circuit, including paths through a translator or driver. A numeric suffix refers to the specified package pad or connector position. Named contacts such as `U3.TIN` describe functions pending channel and footprint selection. Resolve part references against the [engineering BOM](../docs/components.csv). J5 connects the local U5 reader head. S1 goes directly to the pilot PLC's I0 input. No holder status can arrive over the radio.
- Only the arrays in `connectors` assign numbered connector positions. J2 and J4 have separate isolated returns. The two SHIELD labels identify cable-entry provisions. Confirm the cabinet bonding design before routing them. See the [circuit partitions](../docs/hardware.md).
- Treat the SPI clocks as conservative upper bounds for the first bench run. Select a divider that meets the limit. Verify the PN5180 normal-operation transfer edges and BUSY handshake against [NXP section 11.4](https://www.nxp.com/docs/en/data-sheet/PN5180A0XX_C3_C4.pdf#page=17). Keep both memory selects high when idle. Confirm the SAM ordering code, clock interface, addresses and level translation before adding I²C timing settings.

## Commission in order

1. Run the checks. Compare the exported pins with the schematic and harness drawings, including all power, ground, debug and boot contacts outside this signal list. Record the exact board, components, firmware and approved bench limits.
2. On a qualified isolated fixture with no machine outputs connected, verify power sequencing, current limits, default driver disable, watchdog and reset. Measure memory supply margin and retained write time during dips before accepting events.
3. Check FRAM/NOR identification, interrupted writes, RTC validity and clock rollback. Confirm loss of power never restores a previous permission.
4. Verify J2 polarity and isolation with a simulated PLC client and the [reference frames](../docs/protocol.md). Exercise silent frames, grant expiry, retained handoff and recovery.
5. Test S1 separately from repeated authenticated reads. Remove and exchange the card with a stuck contact. Reject a scan before authentication. Verify the exact QR byte stream, delimiter, oversize discard and timeout. Measure response latency while all buses are active.
6. Verify the radio UART with transmission disabled. After approval of the equipment, installation and RF operating conditions, follow the [radio plan](../docs/radio.md) to test join, replay and application receipts. Perform the [acceptance tests](../docs/acceptance.md) before any production connection.

## Limits

The checker compares fixed A0 signal assignments and selected critical endpoints, connector roles, serial settings and storage targets. It cross-checks register coverage, the synthetic station profile, ChirpStack region and gateway channels in the repository templates. It cannot verify a deployed configuration, firmware behavior, electrical continuity, clearance, antenna performance, cryptographic provisioning, response time, hold-up, EMC or machinery safety. The CSV omits passive components, unassigned package pins and power routing. Use reviewed CAD files for fabrication.
