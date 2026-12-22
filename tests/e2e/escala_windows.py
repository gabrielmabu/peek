"""Troca a escala da tela para 150%, como num notebook comum, para os testes de clique e desenho."""

import ctypes
import sys
from ctypes import wintypes

ESCALAS = [100, 125, 150, 175, 200, 225, 250, 300, 350, 400, 450, 500]
u = ctypes.windll.user32


class Cabeca(ctypes.Structure):
    _fields_ = [
        ("tipo", ctypes.c_int),
        ("tamanho", wintypes.UINT),
        ("baixo", wintypes.DWORD),
        ("alto", wintypes.LONG),
        ("id", wintypes.UINT),
    ]


class Ler(ctypes.Structure):
    _fields_ = [("cabeca", Cabeca), ("menor", ctypes.c_int), ("atual", ctypes.c_int), ("maior", ctypes.c_int)]


class Mudar(ctypes.Structure):
    _fields_ = [("cabeca", Cabeca), ("escala", ctypes.c_int)]


caminhos, modos = wintypes.UINT(), wintypes.UINT()
assert u.GetDisplayConfigBufferSizes(2, ctypes.byref(caminhos), ctypes.byref(modos)) == 0
dados, extra = (ctypes.c_byte * (72 * caminhos.value))(), (ctypes.c_byte * (64 * modos.value))()
assert u.QueryDisplayConfig(2, ctypes.byref(caminhos), dados, ctypes.byref(modos), extra, None) == 0
baixo, alto, id_ = (ctypes.c_uint.from_buffer(dados, i).value for i in (0, 4, 8))
ler = Ler(Cabeca(-3, ctypes.sizeof(Ler), baixo, alto, id_))
assert u.DisplayConfigGetDeviceInfo(ctypes.byref(ler)) == 0
recomendada = abs(ler.menor)
print("escalas possíveis:", ESCALAS[: recomendada + ler.maior + 1], "agora:", ESCALAS[recomendada + ler.atual])
nova = Mudar(Cabeca(-4, ctypes.sizeof(Mudar), baixo, alto, id_), ESCALAS.index(int(sys.argv[1])) - recomendada)
assert u.DisplayConfigSetDeviceInfo(ctypes.byref(nova)) == 0, "o Windows recusou a escala"
u.DisplayConfigGetDeviceInfo(ctypes.byref(ler))
print("ficou:", ESCALAS[recomendada + ler.atual])
