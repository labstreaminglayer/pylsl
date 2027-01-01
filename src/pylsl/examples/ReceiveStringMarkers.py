"""Example program to demonstrate how to read string-valued markers from LSL."""

from pylsl import StreamInlet, resolve_byprop


def main():
    # first resolve a marker stream on the lab network
    print("looking for a marker stream...")
    streams = resolve_byprop("type", "Markers")

    # create a new inlet to read from the stream
    inlet = StreamInlet(streams[0])

    # Resolution returns only the short description. Keep the full StreamInfo
    # alive while reading the optional metadata from SendStringMarkers.py.
    info = inlet.info()
    codes = info.desc().child("marker_codes")
    modalities = {}
    if not codes.empty():
        marker = codes.child("marker")
        while not marker.empty():
            modalities[marker.child_value("code")] = marker.child_value("modality")
            marker = marker.next_sibling("marker")

    while True:
        # get a new sample (you can also omit the timestamp part if you're not
        # interested in it)
        sample, timestamp = inlet.pull_sample()
        code = sample[0]
        if code in modalities:
            print(f"got {code} ({modalities[code]}) at time {timestamp}")
        else:
            print(f"got {code} at time {timestamp}")


if __name__ == "__main__":
    main()
