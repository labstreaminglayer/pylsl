"""Example program to demonstrate how to send string-valued markers into LSL."""

import random
import time

from pylsl import StreamInfo, StreamOutlet


def main():
    # first create a new stream info (here we set the name to MyMarkerStream,
    # the content-type to Markers, 1 channel, irregular sampling rate,
    # and string-valued data) The last value would be the locally unique
    # identifier for the stream as far as available, e.g.
    # program-scriptname-subjectnumber (you could also omit it but interrupted
    # connections wouldn't auto-recover). The important part is that the
    # content-type is set to 'Markers', because then other programs will know how
    #  to interpret the content
    info = StreamInfo("MyMarkerStream", "Markers", 1, 0, "string", "myuidw43536")

    # These synthetic markers stand for auditory and visual cues. Publish the
    # code meanings once, before creating the outlet. The XML names are local
    # to this example. The SSTIM identifiers can be read without a network lookup.
    modalities = {
        "A": "https://w3id.org/sstim/vocab#modalityAuditory",
        "V": "https://w3id.org/sstim/vocab#modalityVisual",
    }
    codes = info.desc().append_child("marker_codes")
    for code, modality in modalities.items():
        marker = codes.append_child("marker")
        marker.append_child_value("code", code)
        marker.append_child_value("modality", modality)

    # next make an outlet
    outlet = StreamOutlet(info)

    print("now sending markers...")
    markernames = list(modalities)
    while True:
        # pick a sample to send and wait for a bit
        outlet.push_sample([random.choice(markernames)])
        time.sleep(random.random() * 3)


if __name__ == "__main__":
    main()
