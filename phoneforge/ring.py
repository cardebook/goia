#!/usr/bin/env python3
"""PhoneForge: one consented French mobile call through an authorized local Baresip instance."""
import argparse
import json
import re
import socket
import time
import uuid

def normalize(value):
    value=re.sub(r"[ .()-]", "", value)
    if re.fullmatch(r"0[67]\d{8}", value, re.ASCII):
        value="+33"+value[1:]
    if not re.fullmatch(r"\+33[67]\d{8}", value, re.ASCII):
        raise ValueError("Numéro mobile français attendu (06/07 ou +33).")
    return value

def frame(message):
    data=json.dumps(message, ensure_ascii=True).encode("ascii")
    return str(len(data)).encode()+b":"+data+b","

class Decoder:
    def __init__(self):
        self.buf=b""
    def feed(self,data):
        self.buf+=data
        out=[]
        while self.buf:
            header,sep,rest=self.buf.partition(b":")
            if not sep:
                if len(header)>8 or not header.isdigit():
                    raise ValueError("Trame SIP de contrôle invalide")
                break
            if len(header)>8 or not header.isdigit():
                raise ValueError("Longueur invalide")
            size=int(header)
            if size>262144:
                raise ValueError("Trame trop grande")
            if len(rest)<size+1:
                break
            if rest[size:size+1]!=b",":
                raise ValueError("Fin de trame invalide")
            obj=json.loads(rest[:size])
            if not isinstance(obj,dict):
                raise ValueError("Message invalide")
            out.append(obj)
            self.buf=rest[size+1:]
        return out

def ring(number,domain,seconds):
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?",domain):
        raise ValueError("Domaine SIP fourni par l'opérateur attendu.")
    target="sip:"+normalize(number)+"@"+domain
    token=uuid.uuid4().hex
    decoder=Decoder()
    with socket.create_connection(("127.0.0.1",4444),timeout=3) as sock:
        sock.settimeout(.5)
        dial_sent=False
        closed=False
        try:
            dial_sent=True
            sock.sendall(frame({"command":"dial","params":target,"token":token}))
            deadline=time.monotonic()+seconds
            while time.monotonic()<deadline:
                try:
                    data=sock.recv(65536)
                except socket.timeout:
                    continue
                if not data:
                    raise ConnectionError("Moteur déconnecté : vérifier/raccrocher dans Baresip.")
                for event in decoder.feed(data):
                    if event.get("response") is True and event.get("token")==token:
                        if event.get("ok") is not True:
                            raise RuntimeError("Commande refusée par Baresip.")
                        print("Commande acceptée, pas encore une preuve de sonnerie.",flush=True)
                    if event.get("type") in ("CALL_RINGING","CALL_PROGRESS","CALL_ESTABLISHED","CALL_CLOSED") and event.get("direction")=="outgoing":
                        kind=event["type"]
                        print(kind,flush=True)
                        if kind=="CALL_CLOSED":
                            closed=True
                            return kind
                        if kind=="CALL_ESTABLISHED":
                            return kind
            return "TIMEOUT"
        finally:
            if dial_sent and not closed:
                try:
                    sock.sendall(frame({"command":"hangup","params":"","token":uuid.uuid4().hex}))
                    print("Raccrochage demandé ; vérifier la fermeture dans Baresip.",flush=True)
                except OSError:
                    print("Raccrocher manuellement dans Baresip.",flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--domain",required=True,help="Domaine SIP de destination fourni par l'opérateur")
    parser.add_argument("--seconds",type=int,default=15,choices=range(5,21))
    args=parser.parse_args()
    number=normalize(input("Ton numéro mobile : "))
    if input("Instance Baresip dédiée, enregistrée, aucun autre appel, crédit vérifié, numéro à toi ? Taper OUI : ")!="OUI":
        print("Annulé. Aucun appel.")
        return
    print("Résultat :",ring(number,args.domain,args.seconds))
if __name__=="__main__":
    main()
