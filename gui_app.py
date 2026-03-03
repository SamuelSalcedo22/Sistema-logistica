from __future__ import annotations

import uuid
from dataclasses import dataclass
from collections import deque
from typing import Deque, Dict, List, Optional, Tuple

import numpy as np

# UI moderna (azul + negro)
try:
    import ttkbootstrap as tb
    from ttkbootstrap.constants import *
    BOOTSTRAP = True
except ImportError:
    BOOTSTRAP = False

import tkinter as tk
from tkinter import ttk, messagebox


# ----------------------------
# Configuración
# ----------------------------
TAMANOS = ["Pequeño", "Mediano", "Grande"]
ZONAS = ["Centro", "Norte", "Sur", "Oriente", "Occidente"]

# Distancias para la “optimización” de ruta (más cerca primero)
DISTANCIA_ZONA = {
    "Centro": 2,
    "Norte": 4,
    "Oriente": 6,
    "Occidente": 7,
    "Sur": 9,
}


def rango_peso(peso_kg: float) -> str:
    # Ajusta estos rangos si quieres
    if peso_kg <= 2:
        return "Ligero"
    if peso_kg <= 10:
        return "Medio"
    return "Pesado"


def clasificacion(tamano: str, peso_kg: float) -> str:
    return f"{tamano} - {rango_peso(peso_kg)}"


# Categorías del almacén (combinación tamaño + rango de peso)
CATEGORIAS_ALMACEN = [f"{t} - {p}" for t in TAMANOS for p in ["Ligero", "Medio", "Pesado"]]


# ----------------------------
# Modelo de datos
# ----------------------------
@dataclass(frozen=True)
class Paquete:
    id_paquete: str
    cliente: str
    direccion: str
    zona: str
    tamano: str
    peso_kg: float
    categoria: str  # tamaño + rango de peso


# ----------------------------
# Cola de pedidos
# ----------------------------
class ColaPedidos:
    def __init__(self) -> None:
        self._cola: Deque[str] = deque()

    def encolar(self, id_paquete: str) -> None:
        self._cola.append(id_paquete)

    def desencolar(self) -> Optional[str]:
        return self._cola.popleft() if self._cola else None

    def a_lista(self) -> List[str]:
        return list(self._cola)

    def __len__(self) -> int:
        return len(self._cola)


# ----------------------------
# Almacén con estanterías 2D por categoría
# ----------------------------
class Almacen:
    def __init__(self, filas: int, columnas: int, categorias: List[str]) -> None:
        self.filas = filas
        self.columnas = columnas
        self.categorias = categorias

        self.estanterias: Dict[str, np.ndarray] = {}
        self.ubicacion: Dict[str, Tuple[str, int, int]] = {}

        for cat in categorias:
            grid = np.empty((filas, columnas), dtype=object)
            grid[:] = None
            self.estanterias[cat] = grid

    def guardar(self, id_paquete: str, categoria: str) -> bool:
        if categoria not in self.estanterias:
            return False
        grid = self.estanterias[categoria]
        for r in range(self.filas):
            for c in range(self.columnas):
                if grid[r, c] is None:
                    grid[r, c] = id_paquete
                    self.ubicacion[id_paquete] = (categoria, r, c)
                    return True
        return False

    def retirar(self, id_paquete: str) -> bool:
        loc = self.ubicacion.get(id_paquete)
        if not loc:
            return False
        cat, r, c = loc
        self.estanterias[cat][r, c] = None
        del self.ubicacion[id_paquete]
        return True

    def listar_ids(self) -> List[str]:
        return list(self.ubicacion.keys())


# ----------------------------
# Camión con pila (LIFO)
# ----------------------------
class Camion:
    def __init__(self, capacidad: int) -> None:
        self.capacidad = capacidad
        self.pila: List[str] = []
        self.entregados: List[str] = []

    def puede_cargar(self, n: int) -> bool:
        return len(self.pila) + n <= self.capacidad

    def apilar(self, id_paquete: str) -> None:
        if len(self.pila) >= self.capacidad:
            raise ValueError("El camión está lleno.")
        self.pila.append(id_paquete)

    def desapilar(self) -> Optional[str]:
        return self.pila.pop() if self.pila else None

    def reiniciar(self) -> None:
        self.pila.clear()
        self.entregados.clear()

    def __len__(self) -> int:
        return len(self.pila)


# ----------------------------
# Planificación de ruta
# ----------------------------
def planificar_ruta(paquetes: Dict[str, Paquete], ids_seleccionados: List[str]) -> List[str]:
    return sorted(ids_seleccionados, key=lambda pid: DISTANCIA_ZONA.get(paquetes[pid].zona, 999))


def nuevo_id() -> str:
    return str(uuid.uuid4())[:8].upper()


# ----------------------------
# GUI
# ----------------------------
class AppLogistica:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Logística Simulador")
        self.root.geometry("1250x720")

        self.paquetes: Dict[str, Paquete] = {}
        self.cola = ColaPedidos()
        self.almacen = Almacen(filas=4, columnas=6, categorias=CATEGORIAS_ALMACEN)
        self.camion = Camion(capacidad=8)

        self.desbordados: List[str] = []
        self.ruta_activa: List[str] = []

        self._ui_barra_superior()
        self._ui_pestanas()
        self._refrescar_todo()

    # ---------- UI ----------
    def _ui_barra_superior(self) -> None:
        top = ttk.Frame(self.root, padding=12)
        top.pack(fill="x")

        # Título grande
        self.titulo_var = tk.StringVar(value="Logística Simulador")
        ttk.Label(top, textvariable=self.titulo_var, font=("Segoe UI", 14, "bold")).pack(side="left")

        # Estado
        self.estado_var = tk.StringVar(value="")
        ttk.Label(top, textvariable=self.estado_var, font=("Segoe UI", 10)).pack(side="left", padx=18)

        # Configuración camión
        right = ttk.Frame(top)
        right.pack(side="right")

        ttk.Label(right, text="Capacidad del camión").pack(side="left", padx=(0, 8))
        self.capacidad_var = tk.StringVar(value=str(self.camion.capacidad))
        ttk.Entry(right, textvariable=self.capacidad_var, width=6).pack(side="left")
        ttk.Button(right, text="Aplicar", command=self._aplicar_capacidad).pack(side="left", padx=8)

    def _ui_pestanas(self) -> None:
        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill="both", expand=True, padx=12, pady=12)

        self.tab_pedidos = ttk.Frame(self.nb)
        self.tab_almacen = ttk.Frame(self.nb)
        self.tab_camion = ttk.Frame(self.nb)
        self.tab_entregas = ttk.Frame(self.nb)

        self.nb.add(self.tab_pedidos, text="1) Pedidos")
        self.nb.add(self.tab_almacen, text="2) Almacén")
        self.nb.add(self.tab_camion, text="3) Camión")
        self.nb.add(self.tab_entregas, text="4) Entregas")

        self._ui_tab_pedidos()
        self._ui_tab_almacen()
        self._ui_tab_camion()
        self._ui_tab_entregas()

    def _ui_tab_pedidos(self) -> None:
        left = ttk.LabelFrame(self.tab_pedidos, text="Crear pedido", padding=12)
        left.pack(side="left", fill="y", padx=(0, 12), pady=8)

        ttk.Label(left, text="Nombre del cliente").grid(row=0, column=0, sticky="w")
        self.cliente_var = tk.StringVar()
        ttk.Entry(left, textvariable=self.cliente_var, width=32).grid(row=1, column=0, pady=(0, 10), sticky="w")

        ttk.Label(left, text="Dirección").grid(row=2, column=0, sticky="w")
        self.direccion_var = tk.StringVar()
        ttk.Entry(left, textvariable=self.direccion_var, width=32).grid(row=3, column=0, pady=(0, 10), sticky="w")

        ttk.Label(left, text="Zona").grid(row=4, column=0, sticky="w")
        self.zona_var = tk.StringVar(value=ZONAS[0])
        ttk.Combobox(left, textvariable=self.zona_var, values=ZONAS, state="readonly", width=29).grid(
            row=5, column=0, pady=(0, 10), sticky="w"
        )

        ttk.Label(left, text="Tamaño").grid(row=6, column=0, sticky="w")
        self.tamano_var = tk.StringVar(value=TAMANOS[0])
        cb_t = ttk.Combobox(left, textvariable=self.tamano_var, values=TAMANOS, state="readonly", width=29)
        cb_t.grid(row=7, column=0, pady=(0, 10), sticky="w")
        cb_t.bind("<<ComboboxSelected>>", lambda _e: self._actualizar_clasificacion_preview())

        ttk.Label(left, text="Peso en kg").grid(row=8, column=0, sticky="w")
        self.peso_var = tk.StringVar(value="1.0")
        e_peso = ttk.Entry(left, textvariable=self.peso_var, width=10)
        e_peso.grid(row=9, column=0, pady=(0, 10), sticky="w")
        e_peso.bind("<KeyRelease>", lambda _e: self._actualizar_clasificacion_preview())

        self.preview_var = tk.StringVar(value="Clasificación: ")
        ttk.Label(left, textvariable=self.preview_var, font=("Segoe UI", 10, "bold")).grid(row=10, column=0, sticky="w")

        btn = ttk.Button(left, text="Agregar pedido", command=self._agregar_pedido)
        btn.grid(row=11, column=0, sticky="we", pady=(10, 0))

        right = ttk.LabelFrame(self.tab_pedidos, text="Cola de pedidos", padding=12)
        right.pack(side="left", fill="both", expand=True, pady=8)

        self.tree_cola = self._crear_tree_paquetes(right)
        self.tree_cola.pack(fill="both", expand=True)

        self._actualizar_clasificacion_preview()

    def _ui_tab_almacen(self) -> None:
        top = ttk.Frame(self.tab_almacen, padding=12)
        top.pack(fill="x")

        ttk.Button(top, text="Procesar siguiente pedido", command=self._procesar_siguiente).pack(side="left")

        self.desbordados_var = tk.StringVar(value="Desbordados: ninguno")
        ttk.Label(top, textvariable=self.desbordados_var).pack(side="left", padx=12)

        cont = ttk.Frame(self.tab_almacen, padding=12)
        cont.pack(fill="both", expand=True)

        left = ttk.LabelFrame(cont, text="Estantería", padding=12)
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))

        ttk.Label(left, text="Categoría de estantería").pack(anchor="w")
        self.ver_cat_var = tk.StringVar(value=CATEGORIAS_ALMACEN[0])
        ttk.Combobox(left, textvariable=self.ver_cat_var, values=CATEGORIAS_ALMACEN, state="readonly").pack(
            anchor="w", pady=(0, 8)
        )
        ttk.Button(left, text="Actualizar vista", command=self._refrescar_grid).pack(anchor="w", pady=(0, 10))

        self.tree_grid = ttk.Treeview(left, show="headings")
        self.tree_grid.pack(fill="both", expand=True)

        right = ttk.LabelFrame(cont, text="Paquetes guardados", padding=12)
        right.pack(side="left", fill="both", expand=True)

        self.tree_almacen = self._crear_tree_paquetes(right)
        self.tree_almacen.pack(fill="both", expand=True)

    def _ui_tab_camion(self) -> None:
        cont = ttk.Frame(self.tab_camion, padding=12)
        cont.pack(fill="both", expand=True)

        left = ttk.LabelFrame(cont, text="Seleccionar para cargar", padding=12)
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))

        filtros = ttk.Frame(left)
        filtros.pack(fill="x", pady=(0, 10))

        ttk.Label(filtros, text="Filtrar zona").grid(row=0, column=0, sticky="w")
        self.filtro_zona_var = tk.StringVar(value="Todas")
        ttk.Combobox(filtros, textvariable=self.filtro_zona_var, values=["Todas"] + ZONAS, state="readonly", width=12).grid(
            row=1, column=0, padx=(0, 10), sticky="w"
        )

        ttk.Label(filtros, text="Filtrar clasificación").grid(row=0, column=1, sticky="w")
        self.filtro_cat_var = tk.StringVar(value="Todas")
        ttk.Combobox(
            filtros, textvariable=self.filtro_cat_var, values=["Todas"] + CATEGORIAS_ALMACEN, state="readonly", width=20
        ).grid(row=1, column=1, padx=(0, 10), sticky="w")

        ttk.Button(filtros, text="Aplicar filtros", command=self._refrescar_candidatos).grid(row=1, column=2, sticky="w")

        ttk.Label(left, text="Candidatos del almacén").pack(anchor="w")
        self.tree_candidatos = self._crear_tree_paquetes(left, selectmode="extended")
        self.tree_candidatos.pack(fill="both", expand=True)

        abajo = ttk.Frame(left)
        abajo.pack(fill="x", pady=(10, 0))

        ttk.Label(abajo, text="Mínimo de carga").pack(side="left")
        self.min_carga_var = tk.DoubleVar(value=0.25)
        ttk.Scale(abajo, from_=0.0, to=1.0, variable=self.min_carga_var, orient="horizontal").pack(
            side="left", fill="x", expand=True, padx=10
        )

        ttk.Button(left, text="Planear ruta y cargar camión", command=self._planear_y_cargar).pack(fill="x", pady=(10, 0))

        self.ruta_var = tk.StringVar(value="Ruta planificada: ninguna")
        ttk.Label(left, textvariable=self.ruta_var, wraplength=520).pack(fill="x", pady=(10, 0))

        right = ttk.LabelFrame(cont, text="Carga del camión", padding=12)
        right.pack(side="left", fill="both", expand=True)

        self.tree_camion = self._crear_tree_paquetes(right)
        self.tree_camion.pack(fill="both", expand=True)

    def _ui_tab_entregas(self) -> None:
        cont = ttk.Frame(self.tab_entregas, padding=12)
        cont.pack(fill="both", expand=True)

        top = ttk.Frame(cont)
        top.pack(fill="x")

        ttk.Button(top, text="Entregar siguiente", command=self._entregar_siguiente).pack(side="left")
        ttk.Button(top, text="Finalizar ruta", command=self._finalizar_ruta).pack(side="left", padx=10)

        self.check_var = tk.StringVar(value="")
        ttk.Label(top, textvariable=self.check_var).pack(side="left", padx=10)

        left = ttk.LabelFrame(cont, text="Pendientes", padding=12)
        left.pack(side="left", fill="both", expand=True, padx=(0, 12), pady=10)

        self.tree_pendientes = self._crear_tree_paquetes(left)
        self.tree_pendientes.pack(fill="both", expand=True)

        right = ttk.LabelFrame(cont, text="Entregados", padding=12)
        right.pack(side="left", fill="both", expand=True, pady=10)

        self.tree_entregados = self._crear_tree_paquetes(right)
        self.tree_entregados.pack(fill="both", expand=True)

    def _crear_tree_paquetes(self, parent: tk.Widget, selectmode: str = "browse") -> ttk.Treeview:
        cols = ("id", "cliente", "zona", "tamano", "peso", "categoria", "direccion")
        tree = ttk.Treeview(parent, columns=cols, show="headings", selectmode=selectmode, height=12)

        titulos = {
            "id": "ID",
            "cliente": "Cliente",
            "zona": "Zona",
            "tamano": "Tamaño",
            "peso": "Peso",
            "categoria": "Clasificación",
            "direccion": "Dirección",
        }
        widths = {"id": 85, "cliente": 150, "zona": 90, "tamano": 90, "peso": 80, "categoria": 160, "direccion": 260}

        for c in cols:
            tree.heading(c, text=titulos[c])
            tree.column(c, width=widths[c], anchor="w")

        y = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
        x = ttk.Scrollbar(parent, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        y.pack(side="right", fill="y")
        x.pack(side="bottom", fill="x")

        return tree

    # ---------- Acciones ----------
    def _aplicar_capacidad(self) -> None:
        try:
            cap = int(self.capacidad_var.get().strip())
            if cap <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Capacidad inválida", "La capacidad debe ser un número entero positivo.")
            return

        self.camion.capacidad = cap
        self._refrescar_todo()

    def _actualizar_clasificacion_preview(self) -> None:
        tam = self.tamano_var.get().strip()
        try:
            peso = float(self.peso_var.get().strip())
            if peso <= 0:
                raise ValueError
            cat = clasificacion(tam, peso)
            self.preview_var.set(f"Clasificación: {cat}")
        except Exception:
            self.preview_var.set("Clasificación: ")

    def _agregar_pedido(self) -> None:
        cliente = self.cliente_var.get().strip()
        direccion = self.direccion_var.get().strip()
        zona = self.zona_var.get().strip()
        tamano = self.tamano_var.get().strip()

        if not cliente or not direccion:
            messagebox.showerror("Faltan datos", "El nombre del cliente y la dirección son obligatorios.")
            return
        if zona not in ZONAS:
            messagebox.showerror("Zona inválida", "Selecciona una zona válida.")
            return
        if tamano not in TAMANOS:
            messagebox.showerror("Tamaño inválido", "Selecciona un tamaño válido.")
            return

        try:
            peso = float(self.peso_var.get().strip())
            if peso <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Peso inválido", "El peso debe ser un número positivo.")
            return

        cat = clasificacion(tamano, peso)
        if cat not in CATEGORIAS_ALMACEN:
            messagebox.showerror("Clasificación inválida", "No se pudo clasificar el paquete.")
            return

        pid = nuevo_id()
        self.paquetes[pid] = Paquete(pid, cliente, direccion, zona, tamano, peso, cat)
        self.cola.encolar(pid)

        self.cliente_var.set("")
        self.direccion_var.set("")
        self.peso_var.set("1.0")
        self._actualizar_clasificacion_preview()

        self._refrescar_todo()
        messagebox.showinfo("Pedido agregado", f"Se agregó el pedido a la cola. ID: {pid}")

    def _procesar_siguiente(self) -> None:
        pid = self.cola.desencolar()
        if pid is None:
            messagebox.showwarning("Sin pedidos", "No hay pedidos en la cola.")
            return

        p = self.paquetes[pid]
        guardado = self.almacen.guardar(pid, p.categoria)

        if not guardado:
            self.desbordados.append(pid)
            messagebox.showerror("Sin espacio", "No hay espacio en la estantería de esa clasificación.")
        else:
            messagebox.showinfo("Guardado", f"Paquete guardado en almacén. ID: {pid}")

        self._refrescar_todo()

    def _planear_y_cargar(self) -> None:
        seleccionados = self._ids_seleccionados(self.tree_candidatos)
        if not seleccionados:
            messagebox.showerror("Sin selección", "Selecciona al menos un paquete.")
            return

        if not self.camion.puede_cargar(len(seleccionados)):
            messagebox.showerror("Capacidad insuficiente", "No hay espacio suficiente en el camión.")
            return

        min_carga = float(self.min_carga_var.get())
        ratio = len(seleccionados) / float(self.camion.capacidad) if self.camion.capacidad else 0.0
        if ratio < min_carga:
            messagebox.showerror("Carga mínima", "La carga es muy baja. Agrega más paquetes o baja el mínimo.")
            return

        self.ruta_activa = planificar_ruta(self.paquetes, seleccionados)

        # Para que salga en el orden planificado al entregar, se carga al revés
        orden_carga = list(reversed(self.ruta_activa))

        for pid in orden_carga:
            if self.almacen.retirar(pid):
                self.camion.apilar(pid)

        self.ruta_var.set("Ruta planificada: " + ", ".join(self.ruta_activa))
        self._refrescar_todo()
        messagebox.showinfo("Camión cargado", "Se cargó el camión correctamente.")

    def _entregar_siguiente(self) -> None:
        pid = self.camion.desapilar()
        if pid is None:
            messagebox.showwarning("Camión vacío", "No hay paquetes para entregar.")
            return

        self.camion.entregados.append(pid)

        if self.ruta_activa:
            entregados = self.camion.entregados
            esperado = self.ruta_activa[: len(entregados)]
            self.check_var.set("Ruta correcta" if entregados == esperado else "Ruta no coincide")

        self._refrescar_todo()
        messagebox.showinfo("Entregado", f"Paquete entregado. ID: {pid}")

    def _finalizar_ruta(self) -> None:
        self.camion.reiniciar()
        self.ruta_activa = []
        self.ruta_var.set("Ruta planificada: ninguna")
        self.check_var.set("")
        self._refrescar_todo()
        messagebox.showinfo("Ruta finalizada", "Se finalizó la ruta y se limpió el camión.")

    # ---------- Refrescar ----------
    def _refrescar_todo(self) -> None:
        self._refrescar_estado()
        self._llenar_tree(self.tree_cola, self.cola.a_lista())
        self._llenar_tree(self.tree_almacen, self.almacen.listar_ids())
        self._refrescar_candidatos()
        self._refrescar_camion()
        self._refrescar_grid()
        self._refrescar_entregas()
        self._refrescar_desbordados()

    def _refrescar_estado(self) -> None:
        self.estado_var.set(
            f"Cola: {len(self.cola)}   |   Almacén: {len(self.almacen.ubicacion)}   |   "
            f"Camión: {len(self.camion)}/{self.camion.capacidad}   |   Entregados: {len(self.camion.entregados)}"
        )

    def _refrescar_desbordados(self) -> None:
        self.desbordados_var.set("Desbordados: " + (", ".join(self.desbordados) if self.desbordados else "ninguno"))

    def _refrescar_candidatos(self) -> None:
        z = self.filtro_zona_var.get()
        c = self.filtro_cat_var.get()

        ids = self.almacen.listar_ids()

        def ok(pid: str) -> bool:
            p = self.paquetes[pid]
            if z != "Todas" and p.zona != z:
                return False
            if c != "Todas" and p.categoria != c:
                return False
            return True

        filtrados = [pid for pid in ids if ok(pid)]
        self._llenar_tree(self.tree_candidatos, filtrados)

    def _refrescar_camion(self) -> None:
        # Mostrar tope primero
        tope_primero = list(reversed(self.camion.pila))
        self._llenar_tree(self.tree_camion, tope_primero)

    def _refrescar_entregas(self) -> None:
        pendientes = list(reversed(self.camion.pila))
        self._llenar_tree(self.tree_pendientes, pendientes)
        self._llenar_tree(self.tree_entregados, self.camion.entregados)

    def _refrescar_grid(self) -> None:
        cat = self.ver_cat_var.get()
        if cat not in self.almacen.estanterias:
            return

        cols = [f"C{c+1}" for c in range(self.almacen.columnas)]
        self.tree_grid.configure(columns=cols)

        for c in cols:
            self.tree_grid.heading(c, text=c)
            self.tree_grid.column(c, width=105, anchor="center")

        for item in self.tree_grid.get_children():
            self.tree_grid.delete(item)

        grid = self.almacen.estanterias[cat]
        for r in range(self.almacen.filas):
            fila = [(grid[r, c] if grid[r, c] is not None else "----") for c in range(self.almacen.columnas)]
            self.tree_grid.insert("", "end", values=fila)

    def _llenar_tree(self, tree: ttk.Treeview, ids_paquetes: List[str]) -> None:
        for item in tree.get_children():
            tree.delete(item)

        for pid in ids_paquetes:
            p = self.paquetes[pid]
            tree.insert(
                "",
                "end",
                values=(
                    p.id_paquete,
                    p.cliente,
                    p.zona,
                    p.tamano,
                    f"{p.peso_kg:.2f}",
                    p.categoria,
                    p.direccion,
                ),
            )

    def _ids_seleccionados(self, tree: ttk.Treeview) -> List[str]:
        ids: List[str] = []
        for item in tree.selection():
            vals = tree.item(item, "values")
            if vals:
                ids.append(str(vals[0]))
        return ids


def main() -> None:
    if BOOTSTRAP:
        root = tb.Window(themename="darkly")  # negro con acentos azules
    else:
        root = tk.Tk()
        style = ttk.Style(root)
        try:
            style.theme_use("clam")
        except Exception:
            pass

    AppLogistica(root)
    root.mainloop()


if __name__ == "__main__":
    main()