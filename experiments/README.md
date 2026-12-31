# Hardware studies

The production design lives in [architecture](../architecture/README.md).
These studies supply verification models, workload traces or comparisons.

- [Protocol traces](sigrok/README.md) exercise the fabric at its pins.
- [Transaction models](transactions/temporal/) supply independent expectations for cycle checks.
- [Instruction storage](instruction_store/), [SRAM endpoints](row_memory/README.md) and [parallel CRCs](crc_lanes/README.md) retain executable design comparisons.

## Retired studies

The sources and full reports remain in Git at `8b19bd2` under `experiments/`.

- **Loader.** A dense 512-bit bank mapped to 14,660 µm² with indexed latches, 19,278 µm² with one-hot selection and 25,082 µm² with serial flops. These figures exclude host logic and routing.
- **Sparse column routing.** Changing the anchor count and switch position reduced the median PE-to-switch gap from 191 to 78 µm while estimated whole-chip wirelength grew 11.2%. Check both metrics before tightening placement. This trial used a different routing image and stopped at global placement.
- **Area comparison.** The four-lane sparse prototype mapped to 383,381 µm² against 440,946 µm² for its contemporary baseline. The 13.1% reduction included changes to I/O, DMA, configuration and muxes. The prototype needed a different compiler image. Its pin replays did not establish workload routability.
