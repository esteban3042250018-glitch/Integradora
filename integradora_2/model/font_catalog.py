"""Consulta las fuentes que Word tiene disponibles en este equipo."""


def obtener_fuentes_word():
    """Devuelve (fuentes, origen), usando Word Automation cuando está instalado.

    Microsoft Word expone Application.FontNames mediante su API de automatización
    COM. Si Word no está disponible, se usan las fuentes instaladas en el equipo.
    """
    pythoncom = None
    word = None
    inicializado = False

    try:
        import pythoncom as modulo_pythoncom
        from win32com.client import DispatchEx

        pythoncom = modulo_pythoncom
        pythoncom.CoInitialize()
        inicializado = True
        word = DispatchEx('Word.Application')
        word.Visible = False
        word.DisplayAlerts = 0

        coleccion = word.FontNames
        total = int(coleccion.Count)
        fuentes = [
            str(coleccion.Item(indice)).strip()
            for indice in range(1, total + 1)
        ]
        fuentes = sorted({nombre for nombre in fuentes if nombre}, key=str.casefold)
        if fuentes:
            return fuentes, 'Fuentes disponibles en Microsoft Word'
    except Exception:
        # La aplicación sigue funcionando aunque Word no esté instalado.
        pass
    finally:
        if word is not None:
            try:
                word.Quit(SaveChanges=0)
            except Exception:
                pass
        if inicializado and pythoncom is not None:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass

    try:
        from tkinter import font as tkfont
        fuentes = sorted(set(tkfont.families()), key=str.casefold)
    except Exception:
        fuentes = []

    if fuentes:
        return fuentes, 'Fuentes instaladas en este equipo (Word no está disponible)'

    return ['Arial', 'Calibri', 'Times New Roman', 'Courier New'], 'Fuentes básicas'
