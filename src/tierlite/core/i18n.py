"""Internacionalização simples da interface (pt-BR, en, es)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from string import Formatter
from typing import Any

from . import preferences

DEFAULT_LANGUAGE = "en"
LANGUAGES = ("pt_BR", "en", "es")
LANGUAGE_MODES = ("system", "pt_BR", "en", "es")
LANGUAGE_NAMES = {
    "pt_BR": "Português (Brasil)",
    "en": "English",
    "es": "Español",
}
LANGUAGE_SHORT_CODES = {"pt_BR": "PT", "en": "EN", "es": "ES"}

_LANGUAGE_ALIASES = {
    "pt": "pt_BR",
    "pt_br": "pt_BR",
    "pt-br": "pt_BR",
    "ptbr": "pt_BR",
    "portugues": "pt_BR",
    "português": "pt_BR",
    "portuguese": "pt_BR",
    "brasil": "pt_BR",
    "brazil": "pt_BR",
    "en": "en",
    "en_us": "en",
    "en-us": "en",
    "en_gb": "en",
    "en-gb": "en",
    "english": "en",
    "ingles": "en",
    "inglês": "en",
    "es": "es",
    "es_es": "es",
    "es-es": "es",
    "es_ar": "es",
    "es-mx": "es",
    "es_mx": "es",
    "spanish": "es",
    "espanol": "es",
    "español": "es",
}
_SYSTEM_ALIASES = {
    "system": "system",
    "sistema": "system",
    "auto": "system",
    "automatic": "system",
    "automatico": "system",
    "automático": "system",
    "default": "system",
}


def _clean_locale(value: str) -> str:
    text = value.strip()
    for separator in (".", "@"):
        if separator in text:
            text = text.split(separator, 1)[0]
    return text.strip().lower().replace("-", "_")


def parse_language(value: str | None) -> str | None:
    """Converte um código/localidade em ``pt_BR``, ``en`` ou ``es``."""

    if value is None:
        return None
    cleaned = _clean_locale(value)
    if not cleaned:
        return None
    if cleaned in _LANGUAGE_ALIASES:
        return _LANGUAGE_ALIASES[cleaned]
    prefix = cleaned.split("_", 1)[0]
    if prefix == "pt":
        return "pt_BR"
    if prefix == "es":
        return "es"
    if prefix == "en":
        return "en"
    return None


def parse_language_mode(value: str | None) -> str | None:
    """Aceita ``system`` ou um idioma explícito."""

    if value is None:
        return None
    cleaned = value.strip().lower()
    if not cleaned:
        return None
    if cleaned in _SYSTEM_ALIASES:
        return "system"
    return parse_language(value)


def system_language(env: Mapping[str, str] | None = None) -> str:
    """Detecta o idioma pelas variáveis de locale do sistema."""

    source = os.environ if env is None else env
    for key in ("LC_ALL", "LC_MESSAGES", "LANG"):
        raw = source.get(key, "")
        if raw and raw.strip() not in {"C", "POSIX"}:
            language = parse_language(raw)
            if language is not None:
                return language
    language_list = source.get("LANGUAGE", "")
    for item in language_list.split(":"):
        language = parse_language(item)
        if language is not None:
            return language
    return DEFAULT_LANGUAGE


def initial_language_mode() -> str:
    """Modo inicial: ``TIERLITE_LANG`` (ou o nome legado) > salvo > sistema."""

    override = parse_language_mode(preferences.env_language_value())
    if override is not None:
        return override
    return preferences.load_language_mode()


def resolve_language(mode: str) -> str:
    parsed = parse_language_mode(mode)
    if parsed is None or parsed == "system":
        return system_language()
    return parsed


def initial_language() -> str:
    return resolve_language(initial_language_mode())


@dataclass(frozen=True)
class LocalizedText:
    """Texto traduzível guardado por chave para permitir troca ao vivo."""

    key: str
    params: Mapping[str, Any] = field(default_factory=dict)

    def render(self) -> str:
        return t(self.key, **dict(self.params))

    def __str__(self) -> str:
        return self.render()


def msg(key: str, **params: Any) -> LocalizedText:
    return LocalizedText(key, params)


def display_text(value: str | LocalizedText | None) -> str:
    if value is None:
        return ""
    if isinstance(value, LocalizedText):
        return value.render()
    return value


_current_language: str | None = None


def set_language(language: str | None) -> str:
    global _current_language
    parsed = parse_language(language)
    if parsed is not None:
        _current_language = parsed
    elif _current_language is None:
        _current_language = resolve_language(initial_language_mode())
    return _current_language


def get_language() -> str:
    global _current_language
    if _current_language is None:
        _current_language = initial_language()
    return _current_language


def reset_language() -> None:
    """Esquece o idioma em cache (útil em testes e ao reler preferências)."""

    global _current_language
    _current_language = None


def init_language() -> str:
    global _current_language
    _current_language = initial_language()
    return _current_language


def t(key: str, **params: Any) -> str:
    language = get_language()
    catalog = CATALOGS.get(language, CATALOGS[DEFAULT_LANGUAGE])
    template = catalog.get(key)
    if template is None:
        template = CATALOGS[DEFAULT_LANGUAGE].get(key, key)
    if not params:
        return template
    resolved = {
        name: value.render() if isinstance(value, LocalizedText) else value
        for name, value in params.items()
    }
    return template.format(**resolved)


def catalog_keys(language: str) -> set[str]:
    return set(CATALOGS.get(language, {}))


_CATALOG_PT_BR: dict[str, str] = {
    # Ações e botões
    "action.cancel": "Cancelar",
    "action.continue": "Continuar",
    "action.disconnect": "Desconectar",
    "action.retry": "Tentar novamente",
    "service.start": "Iniciar serviço",
    "join.button": "Conectar",
    "join.connecting": "Conectando…",
    "networks.refresh": "Atualizar",
    "networks.refreshing": "Atualizando…",
    # Cabeçalho e tema
    "app.subtitle": "Controle simples das suas redes",
    "service.pill.running": "Serviço ativo",
    "service.pill.starting": "Iniciando serviço…",
    "service.pill.stopped": "Serviço parado",
    "service.pill.unknown": "Verificando…",
    "service.pill.unavailable": "Indisponível",
    "theme.button": "Tema: {label}",
    "theme.mode.system": "Sistema",
    "theme.mode.light": "Claro",
    "theme.mode.dark": "Escuro",
    "theme.tooltip": "Alternar tema: Sistema → Claro → Escuro (a escolha fica salva)",
    "theme.accessible": "Tema da interface: {label}",
    "language.tooltip": "Alterar idioma",
    "language.accessible": "Idioma: {name}",
    "language.system": "Automático (sistema)",
    # Avisos do serviço
    "banner.start_failed": "Não foi possível iniciar o serviço: {error}",
    "banner.service_stopped": (
        "O serviço do ZeroTier está parado. Inicie o serviço para conectar e "
        "listar redes."
    ),
    "banner.starting": "Iniciando o serviço do ZeroTier…",
    "banner.checking": "Verificando o serviço do ZeroTier…",
    "banner.unknown": "Não foi possível detectar o estado do serviço do ZeroTier.",
    # Conectar a uma rede
    "join.title": "Conectar a uma rede",
    "join.hint": "Informe o ID de 16 caracteres da rede que deseja ingressar.",
    "join.placeholder": "Ex.: 8056c2e21c000001",
    "join.input_accessible": "ID da rede",
    # Redes conectadas
    "networks.title": "Redes conectadas",
    "networks.hint": "Redes associadas a este dispositivo.",
    # Servidores salvos
    "saved.title": "Servidores salvos",
    "saved.unnamed": "Servidor salvo",
    "saved.remove": "Remover",
    "saved.remove_confirm": "Confirmar remoção?",
    "saved.remove_tooltip": (
        "Remover dos servidores salvos (não desconecta a rede)"
    ),
    "saved.remove_confirm_tooltip": "Clique novamente para confirmar a remoção",
    "placeholder.fatal.title": "ZeroTier indisponível",
    "placeholder.stopped.title": "Serviço parado",
    "placeholder.stopped.detail": (
        "Inicie o serviço do ZeroTier acima para listar e conectar redes."
    ),
    "placeholder.starting.title": "Iniciando o serviço…",
    "placeholder.starting.detail": "Aguarde enquanto o ZeroTier fica pronto.",
    "placeholder.checking.title": "Verificando o serviço…",
    "placeholder.checking.detail": "Aguarde um instante.",
    "placeholder.unknown.title": "Estado do serviço indisponível",
    "placeholder.unknown.detail": (
        "Não foi possível verificar se o ZeroTier está em execução."
    ),
    "placeholder.loading.title": "Carregando redes…",
    "placeholder.loading.detail": "Consultando o serviço do ZeroTier.",
    "placeholder.error.title": "Não foi possível listar as redes",
    "placeholder.not_loaded.title": "Redes não carregadas",
    "placeholder.not_loaded.detail": (
        "Clique em Atualizar para consultar as redes conectadas."
    ),
    "placeholder.empty.title": "Nenhuma rede conectada",
    "placeholder.empty.detail": "Informe o ID de uma rede acima para se conectar.",
    # Linhas de rede
    "network.no_ip": "Sem endereço IP atribuído",
    "network.unnamed": "Rede sem nome",
    "network.status.ok": "Conectado",
    "network.status.requesting_configuration": "Solicitando configuração",
    "network.status.access_denied": "Acesso negado",
    "network.status.not_found": "Rede não encontrada",
    "network.status.port_error": "Erro na porta virtual",
    "network.status.client_too_old": "Cliente desatualizado",
    "network.status.authentication_required": "Autenticação necessária",
    "network.status.initializing": "Inicializando",
    "network.status.unknown": "Desconhecido",
    "network.type.private": "Privada",
    "network.type.public": "Pública",
    # Mensagens
    "message.service_started": "Serviço iniciado. Carregando redes…",
    "message.service_running_click_refresh": (
        "Serviço ativo. Clique em Atualizar para listar as redes."
    ),
    "message.admin_session_expired": (
        "Sessão de administrador expirada. Clique em Atualizar para consultar "
        "as redes novamente."
    ),
    "message.networks_refreshed": "Redes atualizadas.",
    "message.join_requested": (
        "Solicitação de conexão enviada. A rede pode levar alguns segundos para "
        "aparecer como conectada."
    ),
    # Desconectar
    "disconnect.title": "Desconectar rede",
    "disconnect.text": "Desconectar a rede “{name}”?",
    "disconnect.informative": (
        "ID: {id}\n\nVocê deixará de acessar os recursos desta rede neste dispositivo."
    ),
    # Erros
    "error.zerotier_not_installed": (
        "O ZeroTier One não está instalado. Instale o pacote zerotier-one e "
        "abra o aplicativo novamente."
    ),
    "error.no_service_tools": (
        "Não foi possível detectar o serviço: systemctl e pgrep não foram "
        "encontrados no sistema."
    ),
    "error.auth_not_completed": "Autenticação não concluída. Tente novamente.",
    "error.auth_refresh": (
        "Autenticação não concluída. Clique em Atualizar para tentar novamente."
    ),
    "error.auth_dialog": (
        "Autenticação não concluída. Digite a senha para continuar."
    ),
    "error.service_start_timeout": "O serviço não ficou pronto a tempo.",
    "error.process_terminated": "O processo foi encerrado inesperadamente.",
    "error.launch_failed": "Não foi possível executar “{command}”: {detail}",
    "error.service_not_running": "O serviço do ZeroTier não está em execução.",
    "error.network_already_listed": (
        "Esta rede já está listada nas redes conectadas."
    ),
    "error.network_not_found": "Rede não encontrada.",
    "error.invalid_network_id": (
        "O ID da rede deve ter exatamente 16 caracteres hexadecimais (0-9, a-f)."
    ),
    "error.invalid_network_id_detail": "ID de rede inválido ({detail}).",
    "error.permission_sudo": "Seu usuário não tem permissão para usar o sudo.",
    "error.askpass_failed": "O sudo não conseguiu abrir o diálogo de senha.",
    "error.operation_not_authorized": (
        "Operação não autorizada pelo serviço do ZeroTier."
    ),
    "error.command_failed": "Falha ao executar o comando ({detail}).",
    "error.exit_code": "código de saída {returncode}",
    "error.missing_sudo": (
        "O sudo não foi encontrado. Instale o sudo ou execute o aplicativo como root."
    ),
    "error.missing_zerotier_cli": (
        "O zerotier-cli não foi encontrado. Instale o ZeroTier One para continuar."
    ),
    "error.missing_systemctl": (
        "O systemctl não foi encontrado; não é possível iniciar o serviço "
        "automaticamente."
    ),
    "error.parse.unexpected_response": "Resposta inesperada do zerotier-cli.",
    "error.parse.networks": (
        "Não foi possível interpretar a lista de redes retornada pelo zerotier-cli."
    ),
    "error.parse.invalid_json": (
        "Resposta JSON inválida do zerotier-cli: {detail}."
    ),
    # Resultados de ações
    "action_result.join": "Solicitação de conexão enviada.",
    "action_result.leave": "Rede desconectada.",
    "action_result.start": "Serviço iniciado.",
    "action_result.generic": "Operação concluída.",
    # Diálogo de senha
    "askpass.window_title": "Autenticação necessária",
    "askpass.title": "Senha de administrador",
    "askpass.placeholder": "Digite sua senha",
    "askpass.default_message": (
        "O ZeroTier precisa de privilégios de administrador para continuar."
    ),
    "askpass.prompt_message": (
        "Digite sua senha para autorizar a operação no ZeroTier."
    ),
    "askpass.default_prompt": "Senha de administrador:",
}

_CATALOG_EN: dict[str, str] = {
    # Actions and buttons
    "action.cancel": "Cancel",
    "action.continue": "Continue",
    "action.disconnect": "Disconnect",
    "action.retry": "Try again",
    "service.start": "Start service",
    "join.button": "Connect",
    "join.connecting": "Connecting…",
    "networks.refresh": "Refresh",
    "networks.refreshing": "Refreshing…",
    # Header and theme
    "app.subtitle": "Simple control of your networks",
    "service.pill.running": "Service running",
    "service.pill.starting": "Starting service…",
    "service.pill.stopped": "Service stopped",
    "service.pill.unknown": "Checking…",
    "service.pill.unavailable": "Unavailable",
    "theme.button": "Theme: {label}",
    "theme.mode.system": "System",
    "theme.mode.light": "Light",
    "theme.mode.dark": "Dark",
    "theme.tooltip": "Switch theme: System → Light → Dark (your choice is saved)",
    "theme.accessible": "Interface theme: {label}",
    "language.tooltip": "Change language",
    "language.accessible": "Language: {name}",
    "language.system": "Automatic (system)",
    # Service banners
    "banner.start_failed": "Could not start the service: {error}",
    "banner.service_stopped": (
        "The ZeroTier service is stopped. Start the service to connect and "
        "list networks."
    ),
    "banner.starting": "Starting the ZeroTier service…",
    "banner.checking": "Checking the ZeroTier service…",
    "banner.unknown": "Could not detect the ZeroTier service status.",
    # Join a network
    "join.title": "Connect to a network",
    "join.hint": "Enter the 16-character ID of the network you want to join.",
    "join.placeholder": "e.g. 8056c2e21c000001",
    "join.input_accessible": "Network ID",
    # Connected networks
    "networks.title": "Connected networks",
    "networks.hint": "Networks associated with this device.",
    # Saved servers
    "saved.title": "Saved servers",
    "saved.unnamed": "Saved server",
    "saved.remove": "Remove",
    "saved.remove_confirm": "Confirm removal?",
    "saved.remove_tooltip": (
        "Remove from saved servers (does not disconnect the network)"
    ),
    "saved.remove_confirm_tooltip": "Click again to confirm removal",
    "placeholder.fatal.title": "ZeroTier unavailable",
    "placeholder.stopped.title": "Service stopped",
    "placeholder.stopped.detail": (
        "Start the ZeroTier service above to list and connect networks."
    ),
    "placeholder.starting.title": "Starting the service…",
    "placeholder.starting.detail": "Please wait while ZeroTier becomes ready.",
    "placeholder.checking.title": "Checking the service…",
    "placeholder.checking.detail": "Please wait a moment.",
    "placeholder.unknown.title": "Service status unavailable",
    "placeholder.unknown.detail": "Could not check whether ZeroTier is running.",
    "placeholder.loading.title": "Loading networks…",
    "placeholder.loading.detail": "Querying the ZeroTier service.",
    "placeholder.error.title": "Could not list networks",
    "placeholder.not_loaded.title": "Networks not loaded",
    "placeholder.not_loaded.detail": "Click Refresh to query the connected networks.",
    "placeholder.empty.title": "No connected networks",
    "placeholder.empty.detail": "Enter a network ID above to connect.",
    # Network rows
    "network.no_ip": "No assigned IP address",
    "network.unnamed": "Unnamed network",
    "network.status.ok": "Connected",
    "network.status.requesting_configuration": "Requesting configuration",
    "network.status.access_denied": "Access denied",
    "network.status.not_found": "Network not found",
    "network.status.port_error": "Virtual port error",
    "network.status.client_too_old": "Client too old",
    "network.status.authentication_required": "Authentication required",
    "network.status.initializing": "Initializing",
    "network.status.unknown": "Unknown",
    "network.type.private": "Private",
    "network.type.public": "Public",
    # Messages
    "message.service_started": "Service started. Loading networks…",
    "message.service_running_click_refresh": (
        "Service running. Click Refresh to list networks."
    ),
    "message.admin_session_expired": (
        "Administrator session expired. Click Refresh to query the networks again."
    ),
    "message.networks_refreshed": "Networks refreshed.",
    "message.join_requested": (
        "Connection request sent. The network may take a few seconds to appear "
        "as connected."
    ),
    # Disconnect
    "disconnect.title": "Disconnect network",
    "disconnect.text": "Disconnect network “{name}”?",
    "disconnect.informative": (
        "ID: {id}\n\nYou will no longer access this network's resources on this device."
    ),
    # Errors
    "error.zerotier_not_installed": (
        "ZeroTier One is not installed. Install the zerotier-one package and "
        "open the application again."
    ),
    "error.no_service_tools": (
        "Could not detect the service: systemctl and pgrep were not found on "
        "the system."
    ),
    "error.auth_not_completed": "Authentication not completed. Try again.",
    "error.auth_refresh": "Authentication not completed. Click Refresh to try again.",
    "error.auth_dialog": "Authentication not completed. Enter your password to continue.",
    "error.service_start_timeout": "The service did not become ready in time.",
    "error.process_terminated": "The process ended unexpectedly.",
    "error.launch_failed": "Could not run “{command}”: {detail}",
    "error.service_not_running": "The ZeroTier service is not running.",
    "error.network_already_listed": (
        "This network is already listed in the connected networks."
    ),
    "error.network_not_found": "Network not found.",
    "error.invalid_network_id": (
        "The network ID must be exactly 16 hexadecimal characters (0-9, a-f)."
    ),
    "error.invalid_network_id_detail": "Invalid network ID ({detail}).",
    "error.permission_sudo": "Your user does not have permission to use sudo.",
    "error.askpass_failed": "sudo could not open the password dialog.",
    "error.operation_not_authorized": (
        "Operation not authorized by the ZeroTier service."
    ),
    "error.command_failed": "Failed to run the command ({detail}).",
    "error.exit_code": "exit code {returncode}",
    "error.missing_sudo": (
        "sudo was not found. Install sudo or run the application as root."
    ),
    "error.missing_zerotier_cli": (
        "zerotier-cli was not found. Install ZeroTier One to continue."
    ),
    "error.missing_systemctl": (
        "systemctl was not found; the service cannot be started automatically."
    ),
    "error.parse.unexpected_response": "Unexpected response from zerotier-cli.",
    "error.parse.networks": (
        "Could not parse the network list returned by zerotier-cli."
    ),
    "error.parse.invalid_json": "Invalid JSON response from zerotier-cli: {detail}.",
    # Action results
    "action_result.join": "Connection request sent.",
    "action_result.leave": "Network disconnected.",
    "action_result.start": "Service started.",
    "action_result.generic": "Operation completed.",
    # Password dialog
    "askpass.window_title": "Authentication required",
    "askpass.title": "Administrator password",
    "askpass.placeholder": "Enter your password",
    "askpass.default_message": "ZeroTier needs administrator privileges to continue.",
    "askpass.prompt_message": "Enter your password to authorize the ZeroTier operation.",
    "askpass.default_prompt": "Administrator password:",
}

_CATALOG_ES: dict[str, str] = {
    # Acciones y botones
    "action.cancel": "Cancelar",
    "action.continue": "Continuar",
    "action.disconnect": "Desconectar",
    "action.retry": "Intentar de nuevo",
    "service.start": "Iniciar servicio",
    "join.button": "Conectar",
    "join.connecting": "Conectando…",
    "networks.refresh": "Actualizar",
    "networks.refreshing": "Actualizando…",
    # Encabezado y tema
    "app.subtitle": "Control simple de tus redes",
    "service.pill.running": "Servicio activo",
    "service.pill.starting": "Iniciando servicio…",
    "service.pill.stopped": "Servicio detenido",
    "service.pill.unknown": "Verificando…",
    "service.pill.unavailable": "No disponible",
    "theme.button": "Tema: {label}",
    "theme.mode.system": "Sistema",
    "theme.mode.light": "Claro",
    "theme.mode.dark": "Oscuro",
    "theme.tooltip": "Cambiar tema: Sistema → Claro → Oscuro (la elección se guarda)",
    "theme.accessible": "Tema de la interfaz: {label}",
    "language.tooltip": "Cambiar idioma",
    "language.accessible": "Idioma: {name}",
    "language.system": "Automático (sistema)",
    # Avisos del servicio
    "banner.start_failed": "No se pudo iniciar el servicio: {error}",
    "banner.service_stopped": (
        "El servicio de ZeroTier está detenido. Inicia el servicio para "
        "conectar y listar redes."
    ),
    "banner.starting": "Iniciando el servicio de ZeroTier…",
    "banner.checking": "Verificando el servicio de ZeroTier…",
    "banner.unknown": "No se pudo detectar el estado del servicio de ZeroTier.",
    # Conectar a una red
    "join.title": "Conectar a una red",
    "join.hint": "Introduce el ID de 16 caracteres de la red a la que quieres unirte.",
    "join.placeholder": "Ej.: 8056c2e21c000001",
    "join.input_accessible": "ID de la red",
    # Redes conectadas
    "networks.title": "Redes conectadas",
    "networks.hint": "Redes asociadas a este dispositivo.",
    # Servidores guardados
    "saved.title": "Servidores guardados",
    "saved.unnamed": "Servidor guardado",
    "saved.remove": "Eliminar",
    "saved.remove_confirm": "¿Confirmar eliminación?",
    "saved.remove_tooltip": (
        "Eliminar de los servidores guardados (no desconecta la red)"
    ),
    "saved.remove_confirm_tooltip": "Haz clic de nuevo para confirmar la eliminación",
    "placeholder.fatal.title": "ZeroTier no disponible",
    "placeholder.stopped.title": "Servicio detenido",
    "placeholder.stopped.detail": (
        "Inicia el servicio de ZeroTier arriba para listar y conectar redes."
    ),
    "placeholder.starting.title": "Iniciando el servicio…",
    "placeholder.starting.detail": "Espera mientras ZeroTier está listo.",
    "placeholder.checking.title": "Verificando el servicio…",
    "placeholder.checking.detail": "Espera un momento.",
    "placeholder.unknown.title": "Estado del servicio no disponible",
    "placeholder.unknown.detail": (
        "No se pudo verificar si ZeroTier está en ejecución."
    ),
    "placeholder.loading.title": "Cargando redes…",
    "placeholder.loading.detail": "Consultando el servicio de ZeroTier.",
    "placeholder.error.title": "No se pudieron listar las redes",
    "placeholder.not_loaded.title": "Redes no cargadas",
    "placeholder.not_loaded.detail": (
        "Haz clic en Actualizar para consultar las redes conectadas."
    ),
    "placeholder.empty.title": "Ninguna red conectada",
    "placeholder.empty.detail": "Introduce un ID de red arriba para conectarte.",
    # Filas de red
    "network.no_ip": "Sin dirección IP asignada",
    "network.unnamed": "Red sin nombre",
    "network.status.ok": "Conectado",
    "network.status.requesting_configuration": "Solicitando configuración",
    "network.status.access_denied": "Acceso denegado",
    "network.status.not_found": "Red no encontrada",
    "network.status.port_error": "Error en el puerto virtual",
    "network.status.client_too_old": "Cliente desactualizado",
    "network.status.authentication_required": "Autenticación requerida",
    "network.status.initializing": "Inicializando",
    "network.status.unknown": "Desconocido",
    "network.type.private": "Privada",
    "network.type.public": "Pública",
    # Mensajes
    "message.service_started": "Servicio iniciado. Cargando redes…",
    "message.service_running_click_refresh": (
        "Servicio activo. Haz clic en Actualizar para listar las redes."
    ),
    "message.admin_session_expired": (
        "Sesión de administrador expirada. Haz clic en Actualizar para "
        "consultar las redes de nuevo."
    ),
    "message.networks_refreshed": "Redes actualizadas.",
    "message.join_requested": (
        "Solicitud de conexión enviada. La red puede tardar unos segundos en "
        "aparecer como conectada."
    ),
    # Desconectar
    "disconnect.title": "Desconectar red",
    "disconnect.text": "¿Desconectar la red “{name}”?",
    "disconnect.informative": (
        "ID: {id}\n\nDejarás de acceder a los recursos de esta red en este dispositivo."
    ),
    # Errores
    "error.zerotier_not_installed": (
        "ZeroTier One no está instalado. Instala el paquete zerotier-one y "
        "abre la aplicación de nuevo."
    ),
    "error.no_service_tools": (
        "No se pudo detectar el servicio: systemctl y pgrep no se encontraron "
        "en el sistema."
    ),
    "error.auth_not_completed": "Autenticación no completada. Inténtalo de nuevo.",
    "error.auth_refresh": (
        "Autenticación no completada. Haz clic en Actualizar para intentarlo de nuevo."
    ),
    "error.auth_dialog": (
        "Autenticación no completada. Introduce la contraseña para continuar."
    ),
    "error.service_start_timeout": "El servicio no estuvo listo a tiempo.",
    "error.process_terminated": "El proceso finalizó inesperadamente.",
    "error.launch_failed": "No se pudo ejecutar “{command}”: {detail}",
    "error.service_not_running": "El servicio de ZeroTier no está en ejecución.",
    "error.network_already_listed": "Esta red ya aparece en las redes conectadas.",
    "error.network_not_found": "Red no encontrada.",
    "error.invalid_network_id": (
        "El ID de la red debe tener exactamente 16 caracteres hexadecimales (0-9, a-f)."
    ),
    "error.invalid_network_id_detail": "ID de red no válido ({detail}).",
    "error.permission_sudo": "Tu usuario no tiene permiso para usar sudo.",
    "error.askpass_failed": "sudo no pudo abrir el diálogo de contraseña.",
    "error.operation_not_authorized": (
        "Operación no autorizada por el servicio de ZeroTier."
    ),
    "error.command_failed": "Error al ejecutar el comando ({detail}).",
    "error.exit_code": "código de salida {returncode}",
    "error.missing_sudo": "No se encontró sudo. Instala sudo o ejecuta la aplicación como root.",
    "error.missing_zerotier_cli": (
        "No se encontró zerotier-cli. Instala ZeroTier One para continuar."
    ),
    "error.missing_systemctl": (
        "No se encontró systemctl; no es posible iniciar el servicio automáticamente."
    ),
    "error.parse.unexpected_response": "Respuesta inesperada de zerotier-cli.",
    "error.parse.networks": (
        "No se pudo interpretar la lista de redes devuelta por zerotier-cli."
    ),
    "error.parse.invalid_json": "Respuesta JSON no válida de zerotier-cli: {detail}.",
    # Resultados de acciones
    "action_result.join": "Solicitud de conexión enviada.",
    "action_result.leave": "Red desconectada.",
    "action_result.start": "Servicio iniciado.",
    "action_result.generic": "Operación completada.",
    # Diálogo de contraseña
    "askpass.window_title": "Autenticación requerida",
    "askpass.title": "Contraseña de administrador",
    "askpass.placeholder": "Introduce tu contraseña",
    "askpass.default_message": (
        "ZeroTier necesita privilegios de administrador para continuar."
    ),
    "askpass.prompt_message": (
        "Introduce tu contraseña para autorizar la operación en ZeroTier."
    ),
    "askpass.default_prompt": "Contraseña de administrador:",
}

CATALOGS: dict[str, dict[str, str]] = {
    "pt_BR": _CATALOG_PT_BR,
    "en": _CATALOG_EN,
    "es": _CATALOG_ES,
}


def field_names(template: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(template) if name}
