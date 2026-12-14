use serde::{Deserialize, Serialize};
use std::{
    fs,
    path::PathBuf,
    sync::{Arc, RwLock},
};
use tauri::{
    menu::{Menu, MenuItem, PredefinedMenuItem},
    webview::{NewWindowResponse, WebviewWindowBuilder},
    AppHandle, Manager, State, WebviewUrl,
};
use url::Url;

#[derive(Debug, Serialize, Deserialize)]
struct ServerConfig {
    endpoint: String,
}

#[derive(Clone)]
struct AllowedRemoteHost(Arc<RwLock<Option<String>>>);

fn config_path(app: &AppHandle) -> Result<PathBuf, String> {
    let directory = app
        .path()
        .app_config_dir()
        .map_err(|error| format!("Não foi possível localizar a pasta de configuração: {error}"))?;
    Ok(directory.join("server.json"))
}

fn raw_authority(value: &str) -> Option<&str> {
    let (_, remainder) = value.trim().split_once("://")?;
    remainder.split(['/', '?', '#']).next()
}

fn has_explicit_port(value: &str) -> bool {
    let Some(authority) = raw_authority(value) else {
        return false;
    };
    let host = authority.rsplit_once('@').map_or(authority, |(_, host)| host);
    if host.starts_with('[') {
        return host
            .find(']')
            .and_then(|end| host.get(end + 1..))
            .is_some_and(|suffix| suffix.starts_with(':'));
    }
    host.contains(':')
}

fn validate_endpoint(value: &str) -> Result<Url, String> {
    let endpoint = Url::parse(value.trim())
        .map_err(|_| "Informe um endereço HTTPS válido do SFI.".to_string())?;
    let authority = raw_authority(value).unwrap_or_default();

    if endpoint.scheme() != "https"
        || endpoint.host_str().is_none()
        || authority.contains('@')
        || has_explicit_port(value)
        || !endpoint.username().is_empty()
        || endpoint.password().is_some()
        || endpoint.query().is_some()
        || endpoint.fragment().is_some()
        || endpoint.port().is_some()
        || endpoint.port_or_known_default() != Some(443)
    {
        return Err("Por segurança, use um endereço HTTPS válido do SFI, sem usuário, senha, porta personalizada, consulta ou fragmento.".to_string());
    }

    Ok(endpoint)
}

fn is_setup_origin(url: &Url) -> bool {
    // Tauri uses tauri://localhost on platforms with a custom scheme and
    // http://tauri.localhost on Windows WebView2 unless HTTPS scheme is enabled.
    let local_origin = (url.scheme() == "tauri" && url.host_str() == Some("localhost"))
        || (url.scheme() == "http" && url.host_str() == Some("tauri.localhost"));
    local_origin
        && url.port().is_none()
        && url.username().is_empty()
        && url.password().is_none()
}

fn is_allowed_navigation(url: &Url, allowed_host: &RwLock<Option<String>>) -> bool {
    let Ok(allowed_host) = allowed_host.read() else {
        return false;
    };

    // The setup origin is trusted only before a server is configured. Once a
    // remote SFI host is active, that page must not navigate back to the local
    // origin and regain access to the setup-only configure_server command.
    if is_setup_origin(url) {
        return allowed_host.is_none();
    }

    if url.scheme() != "https"
        || !url.username().is_empty()
        || url.password().is_some()
        || url.port().is_some()
        || url.port_or_known_default() != Some(443)
    {
        return false;
    }

    allowed_host.as_deref().is_some_and(|host| Some(host) == url.host_str())
}

fn set_allowed_host(state: &AllowedRemoteHost, endpoint: Option<&Url>) -> Result<(), String> {
    let host = endpoint.map(|url| url.host_str().unwrap_or_default().to_string());
    let mut allowed = state
        .0
        .write()
        .map_err(|_| "Não foi possível atualizar a política de navegação.".to_string())?;
    *allowed = host;
    Ok(())
}

fn recover_config_transaction(path: &std::path::Path) -> Result<(), String> {
    let backup_path = path.with_extension("json.bak");
    let temporary_path = path.with_extension("json.tmp");
    if backup_path.exists() {
        if path.exists() {
            fs::remove_file(&backup_path).map_err(|e| format!("Não foi possível limpar o backup da configuração: {e}"))?;
        } else {
            fs::rename(&backup_path, path).map_err(|e| format!("Não foi possível recuperar a configuração anterior: {e}"))?;
        }
    }
    if temporary_path.exists() {
        fs::remove_file(&temporary_path).map_err(|e| format!("Não foi possível limpar a configuração temporária: {e}"))?;
    }
    Ok(())
}

fn remove_config_artifact(path: &std::path::Path) -> Result<(), String> {
    match fs::remove_file(path) {
        Ok(()) => Ok(()),
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => Ok(()),
        Err(error) => Err(format!("Não foi possível remover um arquivo de configuração: {error}")),
    }
}

fn clear_server_config(path: &std::path::Path) -> Result<(), String> {
    let backup_path = path.with_extension("json.bak");
    let temporary_path = path.with_extension("json.tmp");

    // Remove recovery artifacts first. If any cleanup fails, leave the primary
    // config untouched rather than allowing a stale backup to resurrect it.
    remove_config_artifact(&backup_path)?;
    remove_config_artifact(&temporary_path)?;
    remove_config_artifact(path)
}

fn write_server_config(path: &std::path::Path, contents: &[u8]) -> Result<(), String> {
    let temporary_path = path.with_extension("json.tmp");
    let backup_path = path.with_extension("json.bak");
    if let Some(directory) = path.parent() {
        fs::create_dir_all(directory).map_err(|e| format!("Não foi possível criar a configuração: {e}"))?;
    }
    recover_config_transaction(path)?;
    fs::write(&temporary_path, contents).map_err(|e| format!("Não foi possível salvar a configuração temporária: {e}"))?;
    let had_previous = path.exists();
    if had_previous {
        if let Err(error) = fs::rename(path, &backup_path) {
            let _ = fs::remove_file(&temporary_path);
            return Err(format!("Não foi possível preservar a configuração anterior: {error}"));
        }
    }
    if let Err(error) = fs::rename(&temporary_path, path) {
        let rollback = if had_previous { fs::rename(&backup_path, path).err() } else { None };
        let _ = fs::remove_file(&temporary_path);
        return Err(match rollback {
            Some(e) => format!("Não foi possível concluir a configuração ({error}) e a recuperação também falhou ({e})."),
            None => format!("Não foi possível concluir a configuração: {error}"),
        });
    }
    let _ = fs::remove_file(&backup_path);
    Ok(())
}
fn navigate(window: &tauri::WebviewWindow, endpoint: Url) -> Result<(), String> {
    window
        .navigate(endpoint)
        .map_err(|error| format!("Não foi possível abrir o SFI: {error}"))
}

#[tauri::command]
fn configure_server(
    app: AppHandle,
    window: tauri::WebviewWindow,
    allowed_host: State<'_, AllowedRemoteHost>,
    endpoint: String,
) -> Result<(), String> {
    // The setup screen is the only trusted caller. The remote SFI page shares
    // this WebView, so never let it rewrite the persisted server endpoint.
    let current_url = window
        .url()
        .map_err(|error| format!("Não foi possível verificar a origem da janela: {error}"))?;
    if !is_setup_origin(&current_url) {
        return Err("A configuração do servidor só pode ser alterada pela tela local de configuração.".to_string());
    }

    let endpoint = validate_endpoint(&endpoint)?;
    let path = config_path(&app)?;
    let contents = serde_json::to_vec(&ServerConfig {
        endpoint: endpoint.as_str().to_string(),
    })
    .map_err(|error| format!("Não foi possível serializar a configuração: {error}"))?;
    write_server_config(&path, &contents)?;
    set_allowed_host(&allowed_host, Some(&endpoint))?;
    navigate(&window, endpoint)
}

fn setup_url() -> Result<Url, String> {
    // Tauri's default Windows WebView2 origin uses the http://tauri.localhost
    // scheme. Other platforms use the registered tauri://localhost scheme.
    #[cfg(target_os = "windows")]
    let origin = "http://tauri.localhost";
    #[cfg(not(target_os = "windows"))]
    let origin = "tauri://localhost";

    Url::parse(origin).map_err(|error| format!("Endereço local inválido: {error}"))
}

fn clear_server(app: &AppHandle) -> Result<(), String> {
    let path = config_path(app)?;
    clear_server_config(&path)?;

    let allowed_host = app.state::<AllowedRemoteHost>();
    set_allowed_host(&allowed_host, None)?;

    let window = app
        .get_webview_window("main")
        .ok_or_else(|| "Janela principal não encontrada.".to_string())?;
    navigate(&window, setup_url()?)
}

fn read_saved_endpoint(app: &tauri::App) -> Option<Url> {
    let path = app.path().app_config_dir().ok()?.join("server.json");
    recover_config_transaction(&path).ok()?;
    let contents = fs::read_to_string(path).ok()?;
    let config = serde_json::from_str::<ServerConfig>(&contents).ok()?;
    validate_endpoint(&config.endpoint).ok()
}

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let saved_endpoint = read_saved_endpoint(app);
            let allowed_host = AllowedRemoteHost(Arc::new(RwLock::new(
                saved_endpoint
                    .as_ref()
                    .and_then(|endpoint| endpoint.host_str().map(str::to_string)),
            )));
            app.manage(allowed_host.clone());

            // Keep top-level navigation on the local setup screen or the exact
            // HTTPS host selected by the user. Redirects to other hosts fail closed.
            let navigation_host = allowed_host.0.clone();
            let window = WebviewWindowBuilder::new(
                app,
                "main",
                WebviewUrl::App("index.html".into()),
            )
            .title("SFI")
            .inner_size(1180.0, 780.0)
            .min_inner_size(900.0, 620.0)
            .resizable(true)
            .center()
            .on_navigation(move |url| is_allowed_navigation(url, &navigation_host))
            .on_new_window(|_, _| NewWindowResponse::Deny)
            .build()?;

            if let Some(endpoint) = saved_endpoint {
                window.navigate(endpoint)?;
            }

            let settings = MenuItem::with_id(app, "settings", "Configurar servidor", true, None::<&str>)?;
            let separator = PredefinedMenuItem::separator(app)?;
            let quit = PredefinedMenuItem::quit(app, None)?;
            let menu = Menu::with_items(app, &[&settings, &separator, &quit])?;
            app.set_menu(menu)?;
            app.on_menu_event(|app, event| {
                if event.id() == "settings" {
                    if let Err(error) = clear_server(app) {
                        eprintln!("Não foi possível voltar à configuração do SFI: {error}");
                    }
                }
            });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![configure_server])
        .run(tauri::generate_context!())
        .expect("erro ao iniciar o SFI Desktop");
}

#[cfg(test)]
mod tests {
    use super::{is_allowed_navigation, is_setup_origin, setup_url, validate_endpoint};
    use std::sync::RwLock;
    use url::Url;

    fn test_config_path(label: &str) -> std::path::PathBuf {
        std::env::temp_dir().join(format!("sfi-config-{}-{label}", std::process::id())).join("server.json")
    }

    #[test]
    fn config_write_creates_and_replaces_file() {
        let path = test_config_path("replace");
        let _ = std::fs::remove_dir_all(path.parent().unwrap());
        super::write_server_config(&path, br#"{"endpoint":"https://first.example.com"}"#).unwrap();
        super::write_server_config(&path, br#"{"endpoint":"https://second.example.com"}"#).unwrap();
        assert_eq!(std::fs::read(&path).unwrap(), br#"{"endpoint":"https://second.example.com"}"#);
        assert!(!path.with_extension("json.tmp").exists());
        assert!(!path.with_extension("json.bak").exists());
        let _ = std::fs::remove_dir_all(path.parent().unwrap());
    }

    #[test]
    fn config_write_replaces_corrupt_existing_file() {
        let path = test_config_path("corrupt");
        let _ = std::fs::remove_dir_all(path.parent().unwrap());
        std::fs::create_dir_all(path.parent().unwrap()).unwrap();
        std::fs::write(&path, b"not-json").unwrap();
        super::write_server_config(&path, br#"{"endpoint":"https://recovered.example.com"}"#).unwrap();
        assert_eq!(std::fs::read(&path).unwrap(), br#"{"endpoint":"https://recovered.example.com"}"#);
        let _ = std::fs::remove_dir_all(path.parent().unwrap());
    }

    #[test]
    fn clearing_config_removes_primary_backup_and_temporary_files() {
        let path = test_config_path("clear");
        let _ = std::fs::remove_dir_all(path.parent().unwrap());
        std::fs::create_dir_all(path.parent().unwrap()).unwrap();
        let backup = path.with_extension("json.bak");
        let temporary = path.with_extension("json.tmp");
        std::fs::write(&path, b"current-config").unwrap();
        std::fs::write(&backup, b"stale-backup").unwrap();
        std::fs::write(&temporary, b"stale-temporary").unwrap();

        super::clear_server_config(&path).unwrap();

        assert!(!path.exists());
        assert!(!backup.exists());
        assert!(!temporary.exists());
        let _ = std::fs::remove_dir_all(path.parent().unwrap());
    }

    #[test]
    fn clearing_config_succeeds_when_no_files_exist() {
        let path = test_config_path("clear-empty");
        let _ = std::fs::remove_dir_all(path.parent().unwrap());
        super::clear_server_config(&path).unwrap();
        let _ = std::fs::remove_dir_all(path.parent().unwrap());
    }

    #[test]
    fn config_recovery_restores_backup_after_interruption() {
        let path = test_config_path("recovery");
        let _ = std::fs::remove_dir_all(path.parent().unwrap());
        std::fs::create_dir_all(path.parent().unwrap()).unwrap();
        let backup = path.with_extension("json.bak");
        let temporary = path.with_extension("json.tmp");
        std::fs::write(&backup, b"previous-config").unwrap();
        std::fs::write(&temporary, b"uncommitted-config").unwrap();
        super::recover_config_transaction(&path).unwrap();
        assert_eq!(std::fs::read(&path).unwrap(), b"previous-config");
        assert!(!backup.exists());
        assert!(!temporary.exists());
        let _ = std::fs::remove_dir_all(path.parent().unwrap());
    }
    #[test]
    fn accepts_https_server_root() {
        assert!(validate_endpoint("https://sfi.example.com").is_ok());
        assert!(validate_endpoint("https://sfi.example.com:443").is_err());
    }

    #[test]
    fn accepts_https_endpoint_with_a_path_and_surrounding_whitespace() {
        let endpoint = validate_endpoint("  https://sfi.example.com/tenant/  ").unwrap();
        assert_eq!(endpoint.as_str(), "https://sfi.example.com/tenant/");
    }

    #[test]
    fn rejects_malformed_and_empty_endpoints() {
        assert!(validate_endpoint("").is_err());
        assert!(validate_endpoint("not-a-url").is_err());
        assert!(validate_endpoint("https:///missing-host").is_err());
    }

    #[test]
    fn rejects_plain_http() {
        assert!(validate_endpoint("http://sfi.example.com").is_err());
    }

    #[test]
    fn rejects_embedded_credentials() {
        assert!(validate_endpoint("https://user:password@sfi.example.com").is_err());
        assert!(validate_endpoint("https://@sfi.example.com").is_err());
    }

    #[test]
    fn rejects_custom_ports() {
        assert!(validate_endpoint("https://sfi.example.com:8443").is_err());
    }

    #[test]
    fn rejects_query_and_fragment() {
        assert!(validate_endpoint("https://sfi.example.com/?token=secret").is_err());
        assert!(validate_endpoint("https://sfi.example.com/#session").is_err());
    }

    #[test]
    fn allows_only_the_exact_local_setup_authority() {
        assert!(is_setup_origin(&Url::parse("tauri://localhost").unwrap()));
        assert!(!is_setup_origin(&Url::parse("https://sfi.example.com").unwrap()));
        assert!(is_setup_origin(&Url::parse("http://tauri.localhost").unwrap()));
        assert!(!is_setup_origin(&Url::parse("http://tauri.localhost:1234").unwrap()));
        assert!(!is_setup_origin(&Url::parse("tauri://other-host").unwrap()));
        assert!(!is_setup_origin(&Url::parse("tauri://localhost:1234").unwrap()));
        assert!(!is_setup_origin(&Url::parse("tauri://user@localhost").unwrap()));
    }

    #[test]
    fn setup_url_matches_the_platform_webview_origin() {
        let origin = setup_url().unwrap();
        #[cfg(target_os = "windows")]
        assert!(is_setup_origin(&origin) && origin.as_str() == "http://tauri.localhost/");
        #[cfg(not(target_os = "windows"))]
        assert!(is_setup_origin(&origin) && origin.as_str() == "tauri://localhost");
    }

    #[test]
    fn navigation_is_limited_to_the_configured_https_host() {
        let allowed = RwLock::new(Some("sfi.example.com".to_string()));
        assert!(!is_allowed_navigation(
            &Url::parse("tauri://localhost").unwrap(),
            &allowed
        ));
        assert!(!is_allowed_navigation(
            &Url::parse("http://tauri.localhost").unwrap(),
            &allowed
        ));
        assert!(is_allowed_navigation(
            &Url::parse("https://sfi.example.com/dashboard").unwrap(),
            &allowed
        ));
        assert!(is_allowed_navigation(
            &Url::parse("https://sfi.example.com/auth/callback?code=abc").unwrap(),
            &allowed
        ));
        assert!(!is_allowed_navigation(
            &Url::parse("https://evil.example.net").unwrap(),
            &allowed
        ));
        assert!(!is_allowed_navigation(
            &Url::parse("http://sfi.example.com").unwrap(),
            &allowed
        ));
        assert!(!is_allowed_navigation(
            &Url::parse("https://sfi.example.com:8443").unwrap(),
            &allowed
        ));
        // url::Url normalizes an explicit default HTTPS port to the same
        // origin; navigation remains same-origin and cannot change authority.
        assert!(is_allowed_navigation(
            &Url::parse("https://sfi.example.com:443").unwrap(),
            &allowed
        ));
        assert!(!is_allowed_navigation(
            &Url::parse("https://user@sfi.example.com").unwrap(),
            &allowed
        ));
    }

    #[test]
    fn navigation_fails_closed_without_a_configured_host() {
        let allowed = RwLock::new(None);
        assert!(is_allowed_navigation(
            &Url::parse("tauri://localhost").unwrap(),
            &allowed
        ));
        assert!(is_allowed_navigation(
            &Url::parse("http://tauri.localhost").unwrap(),
            &allowed
        ));
        assert!(!is_allowed_navigation(
            &Url::parse("https://sfi.example.com").unwrap(),
            &allowed
        ));
    }
}
