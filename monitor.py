import sys
import subprocess
import time
import os
import msvcrt
import socket
from collections import deque
import traceback

# ---------------------------------------------------------
# 1. INSTALLATION AUTOMATIQUE DES DÉPENDANCES
# ---------------------------------------------------------
def install_package(package):
    print(f"[*] Installation du module manquant : {package}...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", package])
        print(f"[+] {package} installé avec succès.")
    except Exception as e:
        print(f"[!] Erreur lors de l'installation de {package}: {e}")
        input("Appuyez sur Entrée pour quitter...")
        sys.exit(1)

try:
    import psutil
except ImportError:
    install_package("psutil")
    import psutil

try:
    from rich.live import Live
    from rich.layout import Layout
    from rich.panel import Panel
    from rich.table import Table
    from rich.console import Console, Group
    from rich.text import Text
    from rich.align import Align
    from rich import box
    from rich.progress_bar import ProgressBar
except ImportError:
    install_package("rich")
    from rich.live import Live
    from rich.layout import Layout
    from rich.panel import Panel
    from rich.table import Table
    from rich.console import Console, Group
    from rich.text import Text
    from rich.align import Align
    from rich import box
    from rich.progress_bar import ProgressBar

# ---------------------------------------------------------
# 2. VARIABLES GLOBALES & CONFIGURATION
# ---------------------------------------------------------
cpu_history = deque([0]*60, maxlen=60)
ram_history = deque([0]*60, maxlen=60)
disk_history = deque([0]*60, maxlen=60) # Historique DISK
net_history = deque([0]*60, maxlen=60)

# ---------------------------------------------------------
# 3. FONCTIONS UTILITAIRES
# ---------------------------------------------------------
def get_size_human(bytes_val):
    """Convertit des octets en format lisible (Go, Mo...)."""
    for unit in ['', 'K', 'M', 'G', 'T', 'P']:
        if bytes_val < 1024:
            return f"{(bytes_val):.1f}{unit}o"
        bytes_val /= 1024
    return f"{bytes_val:.1f}Eo"

def get_latency(host="8.8.8.8", port=53, timeout=0.1):
    try:
        start = time.time()
        s = socket.create_connection((host, port), timeout)
        s.close()
        end = time.time()
        return (end - start) * 1000.0
    except:
        return 0.0

def get_graph_string(history_deque, width=25):
    """Génère une sparkline unicode"""
    levels = [" ", "▂", "▃", "▄", "▅", "▆", "▇", "█"]
    
    graph = ""
    # On prend les 'width' dernières valeurs
    data = list(history_deque)[-width:]
    
    for val in data:
        # val est un pourcentage 0-100 (ou plus selon scale)
        # Mais pour sparkline simple on clamp a 100 pour l'instant
        v_clamped = max(0, min(100, val)) 
        idx = int((v_clamped / 100) * (len(levels) - 1))
        graph += levels[idx]
        
    return graph

# ---------------------------------------------------------
# 4. GÉNÉRATION DES PANNEAUX (HYBRIDE: LAYOUT ORIGINAL + STYLE IMAGE)
# ---------------------------------------------------------

def generate_header():
    return Panel(
        Align.center("[bold cyan]PY-BTOP MONITOR - Made by Crime[/bold cyan]"),
        border_style="cyan"
    )

def generate_styled_graph_inner(title, value, unit, history, color="green", max_val=100.0, height=None):
    """
    Crée un block visuel style 'Gaming' (Image user) qui s'insère dans un panel existant.
    [ Valeur Current ] [ Graph ] [ Max ]
    """
    graph_str = get_graph_string(history, width=30)
    
    # 1. Le titre est géré par le panel parent, ici on fait le contenu
    
    # Grid interne
    grid = Table.grid(expand=True, padding=(0,0))
    grid.add_column(justify="left", width=10)
    grid.add_column(justify="center", ratio=1)
    grid.add_column(justify="right", width=10)
    
    val_color = "white"
    if color == "green": val_color = "bright_green"
    elif color == "yellow": val_color = "bright_yellow"
    elif color == "red": val_color = "bright_red"

    # Ligne : VALEUR | GRAPH | MAX
    # On triche un peu sur l'alignement pour ressembler à l'image
    
    # Recherche max historique pour afficher
    data = list(history)
    h_max = max(data) if data else 0
    if h_max < max_val: h_max = max_val # Si max historique inf au 'vrai' max théorique, on peut afficher lequel on veut. Image montre '301' (FPS max?)

    # Construction visuelle
    current_txt = f"[{val_color} bold size=16]{value}{unit}[/]"
    graph_txt = f"[{color}]{graph_str}[/]"
    max_txt = f"[dim]{h_max:.0f}{unit}[/]"
    min_txt = f"[dim]0{unit}[/]" # Baseline

    
    # On empile pour faire comme l'image :
    # Col 1: Current value (High) -> puis new line 0 (Low) ?? Non l'image a 0 en bas a gauche du graph.
    # On va faire simple : Row 1 = Value - Graph - Max
    
    grid.add_row(current_txt, graph_txt, max_txt)
    grid.add_row("", f"[dim left]0{unit}[/]", "") # Juste un petit indicateur 0 en bas du graph

    return Panel(grid, border_style=f"{color} dim", title=f"[bold {color}]{title}[/]", title_align="left")


def generate_cpu_panel(cpu_percent):
    # Partie Stats Texte (comme avant)
    cpu_freq = psutil.cpu_freq().current
    cores = psutil.cpu_count(logical=False)
    threads = psutil.cpu_count(logical=True)

    # Table Info (Old School)
    table_info = Table(show_header=False, expand=True, box=None, padding=(0,1))
    table_info.add_column("Key", style="white")
    table_info.add_column("Val", justify="right", style="bold cyan")
    
    table_info.add_row("FREQ", f"{cpu_freq:.0f} MHz")
    table_info.add_row("CORES", f"{cores}C / {threads}T")

    # Partie 'Image Style' Graph
    color = "green"
    if cpu_percent > 50: color = "yellow"
    if cpu_percent > 80: color = "red"
    
    graph_block = generate_styled_graph_inner("CPU LOAD", f"{cpu_percent:.0f}", "%", cpu_history, color=color)

    # On combine les deux
    return Panel(
        Group(
            graph_block,
            Text(" "), # Spacer
            table_info
        ),
        title="[bold green]PROCESSEUR[/bold green]",
        border_style="green"
    )

def generate_ram_panel():
    mem = psutil.virtual_memory()
    val = mem.percent
    
    # Info Text
    table_info = Table(show_header=False, expand=True, box=None, padding=(0,1))
    table_info.add_column("Key", style="white")
    table_info.add_column("Val", justify="right", style="bold cyan")
    table_info.add_row("TOTAL", get_size_human(mem.total))
    table_info.add_row("USED", get_size_human(mem.used))
    table_info.add_row("FREE", get_size_human(mem.available))

    # Graph Style
    color = "green"
    if val > 60: color = "yellow"
    if val > 85: color = "red"

    graph_block = generate_styled_graph_inner("MEMORY", f"{val:.0f}", "%", ram_history, color=color)

    return Panel(
        Group(
            graph_block,
            Text(" "),
            table_info
        ),
        title="[bold yellow]MÉMOIRE[/bold yellow]",
        border_style="yellow"
    )

def generate_disk_panel():
    # Style Graphique ajouté au Disk aussi pour cohérence
    try:
        usage = psutil.disk_usage("C:\\")
        pct = usage.percent
        
        color = "magenta"
        if pct > 80: color = "red"

        graph_block = generate_styled_graph_inner("DISK (C:)", f"{pct:.0f}", "%", disk_history, color=color)
        
        table_info = Table(show_header=False, expand=True, box=None, padding=(0,1))
        table_info.add_row("FREE", get_size_human(usage.free))
        table_info.add_row("TOTAL", get_size_human(usage.total))

        return Panel(
            Group(graph_block, Text(" "), table_info),
            title="[bold magenta]STOCKAGE[/bold magenta]",
            border_style="magenta"
        )
    except Exception as e:
        return Panel(f"Error: {e}", title="DISK", border_style="red")

def generate_cores_panel():
    # On garde l'ancien style "Grille de barres" exact car demandé ("remettre l'ancien style avc les coeurs")
    per_cpu = psutil.cpu_percent(percpu=True)
    
    table_cores = Table(show_header=False, expand=True, box=None, padding=0)
    # 4 colonnes
    for _ in range(4): table_cores.add_column("C", ratio=1)

    row_cells = []
    for i, p in enumerate(per_cpu):
        c_color = "green" if p < 50 else "yellow" if p < 80 else "red"
        blocks = int((p/100)*10)
        bar_str = f"[{c_color}]{'█'*blocks}{'░'*(10-blocks)}[/]"
        label = f"[dim]C{i+1}[/dim] {bar_str}"
        row_cells.append(label)
        
        if len(row_cells) == 4:
            table_cores.add_row(*row_cells)
            row_cells = []
            
    if row_cells:
        while len(row_cells) < 4: row_cells.append("")
        table_cores.add_row(*row_cells)
        
    return Panel(table_cores, title="[bold white]DÉTAIL COEURS[/bold white]", border_style="white")

def generate_process_table(sort_by='cpu'):
    # L'ancien style exact
    title_str = "TOP PROCESSUS (Trié par [bold underline]CPU[/bold underline])"
    if sort_by == 'ram': title_str = "TOP PROCESSUS (Trié par [bold underline]RAM[/bold underline])"

    table = Table(title=title_str, expand=True, border_style="white", box=None)
    table.add_column("PID", justify="right", style="cyan", no_wrap=True)
    table.add_column("Nom", style="magenta")
    table.add_column("CPU %", justify="right", style="green")
    table.add_column("RAM", justify="right", style="yellow")
    
    procs = []
    for p in psutil.process_iter(['pid', 'name', 'cpu_percent', 'memory_info']):
        try: procs.append(p.info)
        except: pass
    
    if sort_by == 'cpu':
        top_procs = sorted(procs, key=lambda p: p['cpu_percent'] or 0, reverse=True)[:15]
    else:
        top_procs = sorted(procs, key=lambda p: (p['memory_info'].rss if p['memory_info'] else 0), reverse=True)[:15]
    
    for p in top_procs:
        cpu_val = p['cpu_percent'] or 0
        ram_val = p['memory_info'].rss if p['memory_info'] else 0
        
        cpu_str = f"[bold]{cpu_val:.1f}%[/bold]" if sort_by == 'cpu' else f"{cpu_val:.1f}%"
        ram_str = f"[bold]{get_size_human(ram_val)}[/bold]" if sort_by == 'ram' else get_size_human(ram_val)
        
        name = p['name'] if p['name'] else "?"
        table.add_row(str(p['pid']), name[:20], cpu_str, ram_str)
        
    return Panel(table, title="[bold red]PROCESSUS ACTIFS[/bold red]", border_style="red")

def make_layout():
    # LAYOUT ORIGINAL EXACT
    layout = Layout()
    layout.split(
        Layout(name="header", size=3),
        Layout(name="body", ratio=1)
    )
    layout["body"].split_row(
        Layout(name="left", ratio=1),
        Layout(name="main_right", ratio=2)
    )
    layout["main_right"].split_column(
        Layout(name="right", ratio=2), # Processus
        Layout(name="cores", ratio=1)  # Coeurs
    )
    
    layout["left"].split(
        Layout(name="cpu"),
        Layout(name="ram"),
        Layout(name="disk")
    )
    return layout

# ---------------------------------------------------------
# 5. MAIN LOOP
# ---------------------------------------------------------
def main():
    os.system('cls' if os.name == 'nt' else 'clear')
    layout = make_layout()
    
    layout["header"].update(generate_header())
    
    sort_mode = 'cpu'
    
    with Live(layout, refresh_per_second=2, screen=True):
        while True:
            # 1. Mise à jour valeurs
            cpu_val = psutil.cpu_percent(interval=None)
            cpu_history.append(cpu_val)
            
            mem_val = psutil.virtual_memory().percent
            ram_history.append(mem_val)
            
            try:
                disk_val = psutil.disk_usage("C:\\").percent
                disk_history.append(disk_val)
            except: disk_history.append(0)

            # 2. Clavier
            if msvcrt.kbhit():
                try:
                    key = msvcrt.getch().lower()
                    if key == b'r': sort_mode = 'ram'
                    elif key == b'c': sort_mode = 'cpu'
                except: pass
            
            # 3. Update UI
            layout["cpu"].update(generate_cpu_panel(cpu_val))
            layout["ram"].update(generate_ram_panel())
            layout["disk"].update(generate_disk_panel())
            layout["right"].update(generate_process_table(sort_by=sort_mode))
            layout["cores"].update(generate_cores_panel())
            
            time.sleep(0.5)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(e)
        time.sleep(5)
