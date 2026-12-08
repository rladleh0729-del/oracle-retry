"""Oracle 무료 ARM 서버(A1.Flex)를 자리 날 때까지 계속 만들어 보는 스크립트.
값은 전부 환경 변수(GitHub Secrets)에서 받는다."""
import os, sys, time, oci

E = os.environ
cfg = {"user": E["OCI_USER"], "tenancy": E["OCI_TENANCY"], "fingerprint": E["OCI_FINGERPRINT"],
       "key_content": E["OCI_KEY"], "region": E.get("OCI_REGION", "ap-osaka-1")}
T = cfg["tenancy"]
SHAPE = "VM.Standard.A1.Flex"
OCPUS = float(E.get("OCPUS", "1")); MEM = float(E.get("MEM_GB", "6"))
MINUTES = float(E.get("TRY_MINUTES", "50")); GAP = int(E.get("GAP_SEC", "60"))
compute = oci.core.ComputeClient(cfg); net = oci.core.VirtualNetworkClient(cfg)


def out(k, v):
    p = E.get("GITHUB_OUTPUT")
    if p:
        with open(p, "a") as f: f.write(f"{k}={v}\n")


def existing():
    for i in compute.list_instances(T).data:
        if i.shape == SHAPE and i.lifecycle_state not in ("TERMINATED", "TERMINATING"):
            return i
    return None


def public_ip(inst_id):
    for _ in range(30):
        inst = compute.get_instance(inst_id).data
        if inst.lifecycle_state == "RUNNING":
            for a in compute.list_vnic_attachments(T, instance_id=inst_id).data:
                ip = net.get_vnic(a.vnic_id).data.public_ip
                if ip: return ip
        time.sleep(10)
    return "(아직 없음)"


def done(inst, how):
    ip = public_ip(inst.id)
    print(f"성공({how}): {inst.display_name} {inst.lifecycle_state} IP={ip}")
    out("made", "1"); out("ip", ip)
    sys.exit(0)


ex = existing()
if ex:
    done(ex, "이미 있음")

details = oci.core.models.LaunchInstanceDetails(
    availability_domain=E["OCI_AD"], compartment_id=T, shape=SHAPE, display_name="janggi-m4",
    shape_config=oci.core.models.LaunchInstanceShapeConfigDetails(ocpus=OCPUS, memory_in_gbs=MEM),
    source_details=oci.core.models.InstanceSourceViaImageDetails(image_id=E["OCI_IMAGE"]),
    create_vnic_details=oci.core.models.CreateVnicDetails(subnet_id=E["OCI_SUBNET"], assign_public_ip=True),
    metadata={"ssh_authorized_keys": E["SSH_PUBKEY"]})

end = time.time() + MINUTES * 60; n = 0; wait = GAP
while time.time() < end:
    n += 1
    try:
        inst = compute.launch_instance(details).data
        done(inst, f"{n}번째 시도")
    except oci.exceptions.ServiceError as e:
        msg = (e.message or "")[:120]
        print(f"[{time.strftime('%H:%M:%S')}] {n}번째: {e.status} {e.code} {msg}", flush=True)
        if e.status == 429:
            wait = min(wait * 2, 300)          # 너무 자주 → 천천히
        elif "capacity" in msg.lower() or e.status == 500:
            wait = GAP                         # 자리 없음 → 그대로 반복
        else:
            print("자리 문제 아닌 오류라 멈춤"); out("made", "0"); sys.exit(1)
    time.sleep(wait)
print(f"{n}번 시도, 아직 자리 없음"); out("made", "0")
