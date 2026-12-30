"""Host register groups and descriptor offsets."""
from architecture.io.command import BOX, DESCRIPTOR, LINK, SYNC
from architecture.io.link import descriptor_step, link_step
from architecture.primitives.wrappers import bundle, instance


def host():
    descriptors, writes = [], []
    for name, address in (("rd", 0x06), ("wr", 0x0c), ("rd2", 0x44), ("wr2", 0x4c)):
        q = bundle(DESCRIPTOR, **{k: f"{name}_{k}" for k in DESCRIPTOR.widths})
        enable = "ctl_wr && !rd_locked" if name == "rd" else "ctl_wr"
        descriptors += [
            f"  wire [{DESCRIPTOR.width-1}:0] next_{name};",
            instance(descriptor_step, "temporal_descriptorstep", f"{name}_step", write=enable,
                     offset="reg_a", data="c_data", current=q, done=f"{name}_done",
                     start_offset=f"8'h{address:02x}", result=f"next_{name}")]
        writes.append(f"    {q} <= next_{name};")
    return dict(
        STEP=instance(link_step, "temporal_linkstep", "link", staging="|staging",
                      locked="rd_locked", base="rd_base", length="rd_length", ready="mem_ready",
                      valid="mem_rvalid", response="mem_rdata", ctl="ctl_q",
                      result="{c_data,c_op,ctl_wr,go,command,next_sync,next_mailbox,next_link}"),
        DESCRIPTORS="\n".join(descriptors), DESCRIPTOR_WRITES="\n".join(writes),
        LINK=bundle(LINK, req="mem_req", we="mem_we", wait="mem_wait",
                    mem_data="mem_wdata", view="view_hi", pads="bb_val"),
        BOX=bundle(BOX, pending="pend", op="p_op", data="p_data", commit="param_we",
                   cell="param_cell", index="param_addr", value="param_data", oe="bb_oe", od="bb_od"),
        SYNC=bundle(SYNC, first="s1", second="s2", previous="s_prev", sample="pin_s1", pins="pin_s2"),
        LINK_MSB=str(LINK.width-1), BOX_MSB=str(BOX.width-1), SYNC_MSB=str(SYNC.width-1),
        HOST_MSB=str(LINK.width + BOX.width + SYNC.width - 1))
