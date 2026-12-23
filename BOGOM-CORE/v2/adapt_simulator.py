"""Offline selector and codecs for two synthetic formats only. No driver execution."""
from dataclasses import dataclass
import hashlib
import json
import re
from adapt_inventory import ChannelHint, ExistingReadGrant, classify

@dataclass(frozen=True)
class Offer:
    channel: ChannelHint
    protocol: str
    version: int

_ADAPTERS = {("fixture.rgb",1):"rgb-bytes",("fixture.json-rgb",1):"json-rgb"}
_PROTOCOL = re.compile(r"[a-z0-9._-]{1,64}")
PIXELS = bytes((0,0,0, 255,0,0, 0,255,0, 0,0,255))

def choice(offer, grants=(), *, now):
    if (type(offer) is not Offer or type(offer.protocol) is not str
            or not _PROTOCOL.fullmatch(offer.protocol) or type(offer.version) is not int
            or not 1<=offer.version<=65535):
        raise ValueError("invalid fixture offer")
    row=classify((offer.channel,),grants,now=now)[0]
    if row["kind"]!="vision":
        return {"decision":"unsupported_kind","adapter":None}
    adapter=_ADAPTERS.get((offer.protocol,offer.version))
    if not adapter:
        return {"decision":"unknown_protocol_or_version","adapter":None}
    if not row["existing_read"]:
        return {"decision":"read_not_authorized","adapter":None}
    return {"decision":"fixture_adapter_selected","adapter":adapter}

def normalise(offer, raw, grants=(), *, now):
    decision=choice(offer,grants,now=now)
    if decision["decision"]!="fixture_adapter_selected":
        raise PermissionError(decision["decision"])
    if type(raw) is not bytes or len(raw)>1024:
        raise ValueError("invalid fixture input")
    if decision["adapter"]=="rgb-bytes":
        if len(raw)!=12:
            raise ValueError("expected 2x2 RGB")
        return raw
    body=json.loads(raw)
    if type(body) is not list or len(body)!=12 or any(type(n) is not int or not 0<=n<=255 for n in body):
        raise ValueError("expected 12 RGB channel values")
    return bytes(body)

@dataclass(frozen=True)
class FrameDescription:
    """Bounded document understood by the fixture decoder, not executable code."""
    protocol: str
    version: int
    prefix: bytes
    channel_order: str

    def decode(self, packet):
        if type(packet) is not bytes or not packet.startswith(self.prefix):
            raise ValueError("unexpected frame header")
        return _reorder(packet[len(self.prefix):], self.channel_order, "RGB")

    def encode(self, pixels):
        return self.prefix + _reorder(pixels, "RGB", self.channel_order)


def _reorder(pixels, source, target):
    if (type(pixels) is not bytes or len(pixels) != 12
            or type(source) is not str or len(source) != 3 or set(source) != set("RGB")
            or type(target) is not str or len(target) != 3 or set(target) != set("RGB")):
        raise ValueError("expected a 2 by 2, three-channel frame")
    offsets = tuple(source.index(channel) for channel in target)
    return bytes(pixels[base + offset] for base in range(0, len(pixels), 3) for offset in offsets)


def learn_frame_order(offer, prefix, sample, reference, grants=(), *, now):
    """Вывести правило по трём калибровочным пикселям и проверить на четвёртом."""
    plan = choice(offer, grants, now=now)
    if plan["decision"] != "unknown_protocol_or_version":
        return None, plan["decision"]
    if not classify((offer.channel,), grants, now=now)[0]["existing_read"]:
        return None, "read_not_authorized"
    if (type(prefix) is not bytes or not 1 <= len(prefix) <= 32 or type(reference) is not bytes
            or len(reference) != 12 or type(sample) is not bytes
            or len(sample) != len(prefix) + 12 or not sample.startswith(prefix)):
        return None, "unverified_sample"
    wire = sample[len(prefix):]
    signatures = {reference[offset:9:3]: name for offset, name in enumerate("RGB")}
    if len(signatures) != 3:
        return None, "ambiguous_calibration"
    order = "".join(signatures.get(wire[offset:9:3], "?") for offset in range(3))
    if sorted(order) != list("BGR"):
        return None, "unverified_sample"
    candidate = FrameDescription(offer.protocol, offer.version, prefix, order)
    if candidate.decode(sample) != reference:
        return None, "unverified_sample"
    return candidate, "candidate_validated_in_fixture"

def study_unknown(offer, doc, sample, expected_rgb_hash, grants=(), *, now):
    """Test a novel format against a trusted benchmark; never activate a driver."""
    selected=choice(offer,grants,now=now)
    base={"activated":False}
    if selected["decision"]!="unknown_protocol_or_version":
        return base | {"decision":selected["decision"]}
    if not classify((offer.channel,),grants,now=now)[0]["existing_read"]:
        return base | {"decision":"read_not_authorized"}
    if doc is None:
        return base | {"decision":"needs_description"}
    if (type(doc) is not FrameDescription or doc.protocol != offer.protocol
            or type(doc.version) is not int or doc.version != offer.version
            or type(doc.prefix) is not bytes or not 1<=len(doc.prefix)<=32
            or type(doc.channel_order) is not str or len(doc.channel_order) != 3
            or set(doc.channel_order) != set("RGB")):
        return base | {"decision":"unsupported_description"}
    if (type(sample) is not bytes or len(sample)!=len(doc.prefix)+12 or not sample.startswith(doc.prefix)
            or type(expected_rgb_hash) is not str or not re.fullmatch(r"[a-f0-9]{64}",expected_rgb_hash)):
        return base | {"decision":"unverified_sample"}
    result=hashlib.sha256(doc.decode(sample)).hexdigest()
    if result!=expected_rgb_hash:
        return base | {"decision":"unverified_sample"}
    return base | {"decision":"candidate_validated_in_fixture","rgb_sha256":result}


def demo():
    cases=[
        ("synthetic_local_camera",Offer(ChannelHint("sim.cam","vision",True),"fixture.rgb",1),PIXELS),
        ("synthetic_virtual_avatar",Offer(ChannelHint("sim.avatar","vision",True),"fixture.json-rgb",1),
         json.dumps(list(PIXELS)).encode("ascii")),
        ("synthetic_unknown_robot",Offer(ChannelHint("sim.ros.relay","vision",True),"fixture.unknown",1),b""),
        ("synthetic_motion",Offer(ChannelHint("sim.body","motion",True),"fixture.rgb",1),b""),
    ]
    outputs=[]
    for label,offer,raw in cases:
        grants=(ExistingReadGrant(offer.channel.name,20),)
        plan=choice(offer,grants,now=10)
        output={"scenario":label,**plan}
        if plan["adapter"] is not None:
            output["rgb_sha256"]=hashlib.sha256(normalise(offer,raw,grants,now=10)).hexdigest()
        outputs.append(output)
    novel = Offer(ChannelHint("sim.future","vision",True),"fixture.future",7)
    grant = (ExistingReadGrant("sim.future",20),)
    prefix=b"NEXT"
    swizzled=bytes(PIXELS[j] for i in range(0,12,3) for j in (i+2,i+1,i))
    benchmark=hashlib.sha256(PIXELS).hexdigest()
    outputs.append({"scenario":"unseen_without_docs",**study_unknown(
        novel,None,prefix+swizzled,benchmark,grant,now=10)})
    outputs.append({"scenario":"unseen_with_docs",**study_unknown(
        novel,FrameDescription("fixture.future",7,prefix,"BGR"),prefix+swizzled,
        benchmark,grant,now=10)})
    return {"scope":"synthetic_only","command_sent":False,"network_used":False,"results":outputs}

if __name__=="__main__":
    print(json.dumps(demo(),indent=2))
