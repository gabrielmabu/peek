import pytest


@pytest.fixture(autouse=True)
def tela_de_mentira_responde_na_hora(monkeypatch):
    """O programa de verdade leva um instante para mudar depois do clique. O de mentira, não: esperar só atrasa."""
    monkeypatch.setattr("piko.assistente.ferramentas.PACIENCIA", 0.3)
