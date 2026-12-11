"""PDF de uma página HTML do app (service do cliente, hunt do Histórico).

Usa o Microsoft Edge que já vem no Windows, sem janela (modo headless), para "imprimir em PDF" a mesma página
que o cliente abriria. Assim o PDF sai igual ao HTML, sem precisar de biblioteca de PDF no programa.
"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

TEMPO_MAXIMO = 90  # segundos


def achar_edge():
    """Caminho do msedge.exe, ou None."""
    candidatos = []
    for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(var)
        if base:
            candidatos.append(os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"))
    candidatos.append(shutil.which("msedge") or "")
    return next((c for c in candidatos if c and os.path.isfile(c)), None)


def html_para_pdf(html, destino, edge=None, rodar=subprocess.run):
    """Grava o PDF da página em destino. Levanta RuntimeError com uma mensagem para a tela se não der."""
    edge = edge or achar_edge()
    if not edge:
        raise RuntimeError("Não achei o Microsoft Edge neste PC (ele faz o PDF). Salve em HTML.")
    destino = os.path.abspath(destino)
    with tempfile.TemporaryDirectory(prefix="tibiatudo-pdf-") as tmp:
        pagina = os.path.join(tmp, "pagina.html")
        saida = os.path.join(tmp, "saida.pdf")
        with open(pagina, "w", encoding="utf-8", newline="") as f:
            f.write(html)
        cmd = [edge, "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
               "--disable-extensions", f"--user-data-dir={os.path.join(tmp, 'perfil')}",  # não mexe no Edge do usuário
               "--no-pdf-header-footer", "--print-to-pdf-no-header",
               "--virtual-time-budget=10000",  # espera fontes e imagens dos monstros carregarem
               f"--print-to-pdf={saida}", Path(pagina).as_uri()]
        try:
            rodar(cmd, timeout=TEMPO_MAXIMO, capture_output=True,
                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise RuntimeError("O Edge demorou demais para fazer o PDF. Tente de novo ou salve em HTML.")
        except OSError as e:
            raise RuntimeError(f"Não consegui abrir o Edge para fazer o PDF: {e}")
        try:
            with open(saida, "rb") as f:
                ok = f.read(5) == b"%PDF-"
        except OSError:
            ok = False
        if not ok:
            raise RuntimeError("O Edge não gerou o PDF. Tente de novo ou salve em HTML.")
        temp_final = destino + ".tmp"
        shutil.copyfile(saida, temp_final)
        os.replace(temp_final, destino)
    return destino
