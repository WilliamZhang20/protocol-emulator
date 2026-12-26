"""Run with the same Liberty argument as area.py."""
from area import HERE, measure

if __name__ == '__main__':
    source = HERE / 'link_options.sv'
    for top in ('line_fault', 'packet_guard', 'rewind', 'ack_window', 'packet_store'):
        measure(top, source)
    for track in (0, 1, 2):
        measure('phase_probe', source, f'TRACK {track}')
