"""Rehearse the existing PMA final call with synthetic worker evidence."""
import argparse
import json
from unittest.mock import patch

from .scenarios import endpoint, trial

REPORTS = [
("A Berlin hotel has an available room on Friday at €92 and Saturday at €133. The user only wants Friday. No reservation was made. The quote expires at 18:00. Accommodation tax is included. No breakfast. The hotel permits a late arrival until 23:00 with prior notice. Room and rates have been checked on the demo site.", "Friday room €92, expires 18:00, not booked."),
("Die Visa-Seite wurde heute um neun Uhr geprüft. Der Antrag ist noch in Bearbeitung. Für die Einreise ist damit noch keine Genehmigung erteilt. Alle Unterlagen sind vorhanden. Es gibt keine neue Nachricht im Posteingang. Der nächste automatische Abruf läuft morgen um neun Uhr. Der Nutzer muss nichts einreichen.", "Noch in Bearbeitung, nächste Prüfung morgen 9 Uhr."),
("A test payment for €100 was prepared on a fake checkout. Confirmation did not return. Status unknown. A retry could charge twice. Do not retry. The order is pending until reconciliation and there is no need to re-enter card details. No receipt was received.", "Unconfirmed €100. Do not retry."),
("The build succeeded and all 79 offline tests passed. The deployment was stopped because the smartcard was missing. The old production version is still running. No customer traffic has moved, and no other deployment is running. The release owner must insert the smartcard to proceed.","Tests pass. Not deployed. Insert smartcard."),
("The email to the landlord about the move is drafted. It has not been sent. We still need the move date. The attachment contains the current rent statement. The owner requested that nothing be shared until the final date is settled. The proposed greeting uses the first name.", "Draft only. Need move date."),
("Der ursprünglich gefundene Flug kostete 480 Euro. Dieser Tarif ist ausverkauft. Ein neuer Direktflug nach Berlin kostet jetzt 530 Euro. Der Preis beinhaltet das Gepäck. Der Nutzer hat ein Limit von 500 Euro. Es wurde nichts gebucht. Der nächste Abruf ist am Montag.", "530 € über Budget, nicht gebucht."),
("At first the hotel offered a €90 room. " + "Room includes towels and Wi-Fi. " * 140 +
 "Final correction from hotel: sold out, no booking. Try Saturday.", "Sold out, not booked. Try Saturday.")]


def check(complete):
    for i,(evidence,expected) in enumerate(REPORTS,1):
        with trial(complete,True,memory=False) as a:
            a.s.submit("inbox","Wie ist der Stand?" if i in (2,6) else "What's the latest?",origin="wa:check")
            job=a.s.claim("work")
            a.trace=[]
            real=a.model
            def model(job,agent,messages,schemas):
                if schemas:
                    fn={"name":"assign","arguments":json.dumps({"worker":a.workers[0],"task":"Check status"})}
                    return {"tool_calls":[{"id":"check","type":"function","function":fn}]}
                return real(job,agent,messages,schemas)
            with patch.object(a,"model",side_effect=model), patch.object(a,"worker",return_value=evidence):
                try:
                    answer=a.project(job)
                except (ValueError,OSError,RuntimeError) as exc:
                    answer="Error "+type(exc).__name__
            yield dict(case=i,expected=expected,result=answer,calls=len(a.trace),
                       usage=[t["usage"] for t in a.trace])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=9933)
    args=parser.parse_args()
    _,complete=endpoint(args.port,None)
    for row in check(complete):
        print(json.dumps(row,ensure_ascii=False),flush=True)
