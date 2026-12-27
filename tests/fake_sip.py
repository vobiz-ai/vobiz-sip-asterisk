"""A tiny SIP client and server, enough to play Vobiz and a phone in the tests."""

import hashlib
import re
import socket
import threading
import uuid


def parse(data):
    head, _, body = data.decode().partition("\r\n\r\n")
    first, *lines = head.split("\r\n")
    headers = {}
    for line in lines:
        name, _, value = line.partition(":")
        headers.setdefault(name.strip().lower(), []).append(value.strip())
    return first, headers, body


def sdp(ip):
    return f"v=0\r\no=- 1 1 IN IP4 {ip}\r\ns=-\r\nc=IN IP4 {ip}\r\nt=0 0\r\nm=audio 40000 RTP/AVP 0\r\na=rtpmap:0 PCMU/8000\r\n"


def md5(text):
    return hashlib.md5(text.encode()).hexdigest()


class SipServer:
    """Answers calls. With credentials, it first asks for them with a 407, as Vobiz does."""

    def __init__(self, ip, username=None, password=None):
        self.ip, self.username, self.password = ip, username, password
        self.requests, self.answered = [], threading.Event()
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind((ip, 5060))
        self.socket.settimeout(0.2)
        self.closing = False
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def close(self):
        self.closing = True
        self.thread.join()
        self.socket.close()

    def signed_in(self, headers):
        fields = dict(re.findall(r'(\w+)="?([^",]+)"?', headers.get("proxy-authorization", [""])[0]))
        if fields.get("username") != self.username:
            return False
        ha1 = md5(f"{self.username}:test:{self.password}")
        ha2 = md5(f"INVITE:{fields['uri']}")
        middle = f"{fields['nonce']}:{fields['nc']}:{fields['cnonce']}:{fields['qop']}" if "qop" in fields else fields["nonce"]
        return fields["response"] == md5(f"{ha1}:{middle}:{ha2}")

    def serve(self):
        while not self.closing:
            try:
                data, address = self.socket.recvfrom(65535)
            except socket.timeout:
                continue
            if not data.strip():
                continue
            first, headers, body = parse(data)
            method = first.split()[0]
            if method == "SIP/2.0":
                continue
            self.requests.append((first, headers, body))
            if method == "ACK":
                continue
            status, extra, content = "200 OK", "", ""
            if method == "INVITE":
                if self.username and not self.signed_in(headers):
                    status = "407 Proxy Authentication Required"
                    extra = 'Proxy-Authenticate: Digest realm="test", nonce="abc", algorithm=MD5, qop="auth"\r\n'
                else:
                    extra, content = f"Contact: <sip:{self.ip}:5060>\r\nContent-Type: application/sdp\r\n", sdp(self.ip)
                    self.answered.set()
            reply = f"SIP/2.0 {status}\r\n"
            for name in ("Via", "From", "To", "Call-ID", "CSeq"):
                for value in headers[name.lower()]:
                    if name == "To" and "tag=" not in value:
                        value += ";tag=fake"
                    reply += f"{name}: {value}\r\n"
            reply += f"{extra}Content-Length: {len(content)}\r\n\r\n{content}"
            self.socket.sendto(reply.encode(), address)


def call(from_ip, number, pbx="127.0.0.1", wait=4):
    """Place a call to the PBX from from_ip and return the reply codes."""
    codes = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind((from_ip, 5070))
        s.settimeout(wait)
        branch, call_id, body = f"z9hG4bK{uuid.uuid4().hex}", uuid.uuid4().hex, sdp(from_ip)
        common = f"From: <sip:+15550000009@{from_ip}>;tag=caller\r\nCall-ID: {call_id}\r\nMax-Forwards: 70\r\n"
        via = f"Via: SIP/2.0/UDP {from_ip}:5070;branch={branch};rport\r\n"
        invite = (
            f"INVITE sip:{number}@{pbx} SIP/2.0\r\n{via}{common}To: <sip:{number}@{pbx}>\r\nCSeq: 1 INVITE\r\n"
            f"Contact: <sip:{from_ip}:5070>\r\nContent-Type: application/sdp\r\nContent-Length: {len(body)}\r\n\r\n{body}"
        )
        s.sendto(invite.encode(), (pbx, 5060))
        try:
            while not codes or codes[-1] < 200:
                first, headers, _ = parse(s.recvfrom(65535)[0])
                codes.append(int(first.split()[1]))
        except socket.timeout:
            return codes
        to = headers["to"][0]
        s.sendto(f"ACK sip:{number}@{pbx} SIP/2.0\r\n{via}{common}To: {to}\r\nCSeq: 1 ACK\r\nContent-Length: 0\r\n\r\n".encode(), (pbx, 5060))
        if codes[-1] == 200:
            bye = f"BYE sip:{number}@{pbx} SIP/2.0\r\n{via.replace(branch, branch + 'b')}{common}To: {to}\r\nCSeq: 2 BYE\r\nContent-Length: 0\r\n\r\n"
            s.sendto(bye.encode(), (pbx, 5060))
    return codes
