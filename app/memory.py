"""Mémoire temporaire des conversations (perdue au redémarrage du serveur)."""
import time
from collections import OrderedDict

MAX_MESSAGES = 6          # 3 échanges
MAX_CONVERSATIONS = 500   # évite que la mémoire grossisse sans limite
DUREE = 30 * 60           # expiration après 30 minutes d'inactivité

_conversations = OrderedDict()


def historique(site_id, session_id):
    cle = (site_id, session_id)
    element = _conversations.get(cle)
    if element is None:
        return []
    dernier, messages = element
    if time.time() - dernier > DUREE:
        del _conversations[cle]
        return []
    return list(messages)


def ajouter(site_id, session_id, question, reponse):
    cle = (site_id, session_id)
    messages = historique(site_id, session_id)
    messages += [("Visiteur", question), ("Assistant", reponse)]
    _conversations[cle] = (time.time(), messages[-MAX_MESSAGES:])
    _conversations.move_to_end(cle)
    while len(_conversations) > MAX_CONVERSATIONS:
        _conversations.popitem(last=False)