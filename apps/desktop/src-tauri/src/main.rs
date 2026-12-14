use serde::{Deserialize, Serialize};
use std::{fs, path::PathBuf};
use tauri::{menu::{Menu, MenuItem, PredefinedMenuItem}, AppHandle, Manager, WebviewWindow};
use url::Url;

#[derive(Debug, Serialize, Deserialize)]
struct ServerConfig {
    endpoint: String,
}

fn config_path(app: &AppHandle) -> Result<PathBuf, String> {
    let directory = app
        .path()
        .app_config_dir()
        .map_err(|error| format!("Não foi possível localizar a pasta de configuração: {error}"))?;
    Ok(directory.join("server.json"))
}

fn validate_endpoint(value: &str) -> Result<Url, String> {
    let endpoint = Url::parse(value.trim())
        .map_err(|_| "Informe um endereço HTTPS válido do SFI.".to_string())?;

    if endpoint.scheme() != "https"
        || endpoint.host_str().is_none()
        || !endpoint.username().is_empty()
        || endpoint.password().is_some()
        || endpoint.query().is_some()
        || endpoint.fragment().is_some()
        || endpoint.port_or_known_default() != Some(443)
    {
        return Err("Por segurança, use um endereço HTTPS público, sem usuário, senha, porta personalizada, consulta ou fragmento.".to_string());
    }

    Ok(endpoint)
}

fn is_setup_origin(url: &Url) -> bool {
    url.scheme() == "tauri"
        && url.host_str() == Some("localhost")
        && url.port().is_none()
        && url.username().is_empty()
        && url.password().is_none()
}

fn navigate(window: &WebviewWindow, endpoint: Url) -> Result<(), String> {
    window
        .navigate(endpoint)
        .map_err(|error| format!("Não foi possível abrir o SFI: {error}"))
}

#[tauri::command]
fn configure_server(
    app: AppHandle,
    window: WebviewWindow,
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
    let directory = path
        .parent()
        .ok_or_else(|| "Pasta de configuração inválida.".to_string())?;
    fs::create_dir_all(directory)
        .map_err(|error| format!("Não foi possível criar a configuração: {error}"))?;

    let temporary_path = path.with_extension("json.tmp");
    let contents = serde_json::to_vec(&ServerConfig {
        endpoint: endpoint.as_str().to_string(),
    })
    .map_err(|error| format!("Não foi possível serializar a configuração: {error}"))?;
    fs::write(&temporary_path, contents)
        .map_err(|error| format!("Não foi possível salvar a configuração: {error}"))?;
    fs::rename(&temporary_path, &path)
        .map_err(|error| format!("Não foi possível concluir a configuração: {error}"))?;

    navigate(&window, endpoint)
}

fn clear_server(app: &AppHandle) -> Result<(), String> {
    let path = config_path(app)?;
    if path.exists() {
        fs::remove_file(path)
            .map_err(|error| format!("Não foi possível remover a configuração: {error}"))?;
    }
    let window = app
        .get_webview_window("main")
        .ok_or_else(|| "Janela principal não encontrada.".to_string())?;
    let setup_url = Url::parse("tauri://localhost")
        .map_err(|error| format!("Endereço local inválido: {error}"))?;
    navigate(&window, setup_url)
}

fn load_saved_endpoint(app: &tauri::App) -> Result<(), Box<dyn std::error::Error>> {
    let path = app.path().app_config_dir()?.join("server.json");
    let Ok(contents) = fs::read_to_string(path) else {
        return Ok(());
    };
    let Ok(config) = serde_json::from_str::<ServerConfig>(&contents) else {
        return Ok(());
    };
    let Ok(endpoint) = validate_endpoint(&config.endpoint) else {
        return Ok(());
    };
    if let Some(window) = app.get_webview_window("main") {
        window.navigate(endpoint)?;
    }
    Ok(())
}

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let settings = MenuItem::with_id(app, "settings", "Configurar servidor", true, None::<&str>)?;
            let separator = PredefinedMenuItem::separator(app)?;
            let quit = PredefinedMenuItem::quit(app, None)?;
            let menu = Menu::with_items(app, &[&settings, &separator, &quit])?;
            app.set_menu(menu)?;
            app.on_menu_event(|app, event| {
                if event.id() == "settings" {
                    let _ = clear_server(app);
                }
            });
            load_saved_endpoint(app)?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![configure_server])
        .run(tauri::generate_context!())
        .expect("erro ao iniciar o SFI Desktop");
}

#[cfg(test)]
mod tests {
    use super::{is_setup_origin, validate_endpoint};
    use url::Url;

    #[test]
    fn accepts_https_server_root() {
        assert!(validate_endpoint("https://sfi.example.com").is_ok());
    }

    #[test]
    fn rejects_plain_http() {
        assert!(validate_endpoint("http://sfi.example.com").is_err());
    }

    #[test]
    fn rejects_embedded_credentials() {
        assert!(validate_endpoint("https://user:password@sfi.example.com").is_err());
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
        assert!(!is_setup_origin(&Url::parse("tauri://other-host").unwrap()));
        assert!(!is_setup_origin(&Url::parse("tauri://localhost:1234").unwrap()));
        assert!(!is_setup_origin(&Url::parse("tauri://user@localhost").unwrap()));
    }
}
