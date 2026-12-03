from django import forms


def estilo_bootstrap(form):
    """Aplica las clases de Bootstrap a los campos (los estilos viven en CSS, no en línea)."""
    for campo in form.fields.values():
        w = campo.widget
        if isinstance(w, forms.RadioSelect):
            w.attrs.setdefault("class", "form-check-input")
        elif isinstance(w, forms.CheckboxInput):
            w.attrs.setdefault("class", "form-check-input")
        elif isinstance(w, forms.Select):
            w.attrs.setdefault("class", "form-select")
        else:
            w.attrs.setdefault("class", "form-control")
    return form
