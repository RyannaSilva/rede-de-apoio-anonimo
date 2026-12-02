import threading
import time
import uuid
from collections import deque

TEMPO_MAX_INATIVO = 10 * 60  # 10 min sem atividade -> descarta tudo

_lock = threading.RLock()
_usuarios = {}   # uid -> {papel, estado, sessao, ultimo}
_filas = {"estudante": deque(), "ouvinte": deque()}
_sessoes = {}    # sid -> {estudante, ouvinte, mensagens, prox_id}
_avaliacoes = {"sim": 0, "nao": 0}  # avaliação anônima (diferencial)


def _agora():
    return time.time()


def _encerrar_interno(uid):
    """Apaga a sessão e o histórico; avisa o parceiro."""
    u = _usuarios.get(uid)
    if not u:
        return
    if uid in _filas[u["papel"]]:
        _filas[u["papel"]].remove(uid)
    sid = u["sessao"]
    if sid and sid in _sessoes:
        s = _sessoes.pop(sid)
        s["mensagens"].clear()  # DESCARTE DO HISTÓRICO
        for outro in (s["estudante"], s["ouvinte"]):
            if outro != uid and outro in _usuarios:
                _usuarios[outro]["estado"] = "encerrada"
                _usuarios[outro]["sessao"] = None
    u["estado"] = "encerrada"
    u["sessao"] = None


def _limpar_inativos():
    limite = _agora() - TEMPO_MAX_INATIVO
    for uid in [k for k, v in _usuarios.items() if v["ultimo"] < limite]:
        if uid in _usuarios:
            _encerrar_interno(uid)
            _usuarios.pop(uid, None)


def entrar(papel):
    """Gera ID temporário e tenta parear com alguém da fila oposta."""
    with _lock:
        _limpar_inativos()
        uid = uuid.uuid4().hex  # único dado de identificação: aleatório
        _usuarios[uid] = {"papel": papel, "estado": "aguardando",
                          "sessao": None, "ultimo": _agora()}
        outro = "ouvinte" if papel == "estudante" else "estudante"
        if _filas[outro]:
            parceiro = _filas[outro].popleft()
            sid = uuid.uuid4().hex
            _sessoes[sid] = {papel: uid, outro: parceiro,
                             "mensagens": [], "prox_id": 1}
            for x in (uid, parceiro):
                _usuarios[x]["estado"] = "ativa"
                _usuarios[x]["sessao"] = sid
        else:
            _filas[papel].append(uid)
        return uid


def adicionar_mensagem(uid, texto, risco=False):
    with _lock:
        u = _usuarios.get(uid)
        if not u or u["estado"] != "ativa":
            return False
        s = _sessoes[u["sessao"]]
        s["mensagens"].append({
            "id": s["prox_id"], "autor": uid, "texto": texto,
            "risco": risco, "hora": time.strftime("%H:%M"),
        })
        s["prox_id"] += 1
        u["ultimo"] = _agora()
        return True


def atualizar(uid, depois=0):
    """Retorna (estado, mensagens novas). Nunca expõe o ID do outro."""
    with _lock:
        _limpar_inativos()
        u = _usuarios.get(uid)
        if not u:
            return "inexistente", []
        u["ultimo"] = _agora()
        estado, msgs = u["estado"], []
        if estado == "ativa":
            s = _sessoes[u["sessao"]]
            msgs = [{"id": m["id"],
                     "de": "voce" if m["autor"] == uid else "par",
                     "texto": m["texto"], "risco": m["risco"],
                     "hora": m["hora"]}
                    for m in s["mensagens"] if m["id"] > depois]
        elif estado == "encerrada":
            _usuarios.pop(uid, None)
        return estado, msgs


def encerrar(uid, ajudou=None):
    with _lock:
        if uid not in _usuarios:
            return
        if ajudou in ("sim", "nao"):
            _avaliacoes[ajudou] += 1
        _encerrar_interno(uid)
        _usuarios.pop(uid, None)
        