use super::{
    ApplicationOrigin, CommandActivation, CommandRow, CommandStoreError, LocalApplication,
    MAX_COMMAND_PEERS, MAX_COMMAND_QUERY_BYTES, MAX_DESKTOP_ENTRIES, activate_command,
    application_order, random_row_id,
};
use crate::{SHELL_PROTOCOL_VERSION, ShellPeerId};
use serde::{Deserialize, Serialize};
use std::collections::HashMap;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ApplicationCatalogueQuery {
    version: u16,
    query: String,
    known_generation: String,
}

impl ApplicationCatalogueQuery {
    pub fn decode(bytes: &[u8]) -> Result<Self, CommandStoreError> {
        // A JSON escaped character takes up to six bytes for each query byte.
        if bytes.len() > MAX_COMMAND_QUERY_BYTES * 6 + 256 {
            return Err(CommandStoreError::InvalidQuery);
        }
        let query: Self =
            serde_json::from_slice(bytes).map_err(|_| CommandStoreError::InvalidQuery)?;
        if query.version != SHELL_PROTOCOL_VERSION
            || query.query.len() > MAX_COMMAND_QUERY_BYTES
            || query.query.contains('\0')
            || (!query.known_generation.is_empty()
                && !query
                    .known_generation
                    .parse::<u64>()
                    .is_ok_and(|n| n > 0 && n.to_string() == query.known_generation))
        {
            return Err(CommandStoreError::InvalidQuery);
        }
        Ok(query)
    }
}

#[derive(Debug, Serialize)]
pub struct ApplicationCatalogueRow {
    pub id: String,
    pub name: String,
    pub icon: String,
    pub origin: ApplicationOrigin,
}

#[derive(Debug, Serialize)]
pub struct ApplicationCatalogueReply {
    pub generation: String,
    pub unchanged: bool,
    pub rows: Vec<ApplicationCatalogueRow>,
}

struct LiveCatalogueRows {
    query: String,
    indices: HashMap<String, usize>,
}

pub struct ApplicationCatalogue {
    generation: u64,
    applications: Vec<LocalApplication>,
    peers: HashMap<ShellPeerId, LiveCatalogueRows>,
}

impl Default for ApplicationCatalogue {
    fn default() -> Self {
        Self {
            generation: 1,
            applications: Vec::new(),
            peers: HashMap::new(),
        }
    }
}

impl ApplicationCatalogue {
    pub fn applications(&self) -> &[LocalApplication] {
        &self.applications
    }

    /// A watch event only invalidates IDs when its effective launch snapshot
    /// changes. IDs index this specific snapshot and are never recycled.
    pub fn replace_snapshot(&mut self, mut applications: Vec<LocalApplication>) {
        applications.sort_by(application_order);
        applications.truncate(MAX_DESKTOP_ENTRIES);
        if applications != self.applications {
            self.peers.clear();
            self.generation = self.generation.checked_add(1).unwrap_or(1);
            self.applications = applications;
        }
    }

    pub fn query(
        &mut self,
        peer: ShellPeerId,
        request: &ApplicationCatalogueQuery,
    ) -> Result<ApplicationCatalogueReply, CommandStoreError> {
        let generation = self.generation.to_string();
        let previous = self.peers.get(&peer);
        if request.known_generation == generation
            && previous.is_some_and(|rows| rows.query == request.query)
        {
            return Ok(ApplicationCatalogueReply {
                generation,
                unchanged: true,
                rows: Vec::new(),
            });
        }
        if previous.is_none() && self.peers.len() >= MAX_COMMAND_PEERS {
            return Err(CommandStoreError::TooManyPeers);
        }

        self.peers.remove(&peer);
        let query = request.query.trim().to_ascii_lowercase();
        let mut rows = Vec::new();
        let mut indices = HashMap::new();
        for (index, application) in self.applications.iter().enumerate() {
            if !application.matches(&query) {
                continue;
            }
            let id = random_row_id(&peer, self.generation, index)?;
            indices.insert(id.clone(), index);
            rows.push(ApplicationCatalogueRow {
                id,
                name: application.name.clone(),
                icon: application.icon.clone(),
                origin: application.origin,
            });
        }
        self.peers.insert(
            peer,
            LiveCatalogueRows {
                query: request.query.clone(),
                indices,
            },
        );
        Ok(ApplicationCatalogueReply {
            generation,
            unchanged: false,
            rows,
        })
    }

    pub fn activate(
        &mut self,
        peer: &ShellPeerId,
        id: &str,
    ) -> Result<CommandActivation, CommandStoreError> {
        let index = self
            .peers
            .get(peer)
            .and_then(|set| set.indices.get(id))
            .copied()
            .ok_or(CommandStoreError::UnknownOrStaleRow)?;
        self.peers.remove(peer);
        Ok(activate_command(&CommandRow::OpenApplication(
            self.applications[index].clone(),
        )))
    }

    pub fn disconnect(&mut self, peer: &ShellPeerId) {
        self.peers.remove(peer);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::parse_desktop_entry;
    use std::path::Path;

    fn peer(n: usize) -> ShellPeerId {
        ShellPeerId::from_bus_unique_name(&format!(":1.{n}")).unwrap()
    }
    fn app(id: &str, origin: ApplicationOrigin, icon: &str) -> LocalApplication {
        parse_desktop_entry(&format!("{id}.desktop"), Path::new("/apps/test.desktop"),
            format!("[Desktop Entry]\nType=Application\nName={id}\nName[fr]=fr-{id}\nIcon={icon}\nExec=/usr/bin/test\n").as_bytes(),
            origin,"fr","Blossom",|s| Some(s.into())).unwrap()
    }
    fn query(text: &str, known: &str) -> ApplicationCatalogueQuery {
        ApplicationCatalogueQuery::decode(
            &serde_json::to_vec(&serde_json::json!(
            {"version":1,"query":text,"known_generation":known}))
            .unwrap(),
        )
        .unwrap()
    }

    #[test]
    fn catalogue_lists_localized_system_then_user_matches_without_launch_data() {
        let mut c = ApplicationCatalogue::default();
        c.replace_snapshot(vec![
            app(
                "Alpha",
                ApplicationOrigin::UserInstalled,
                "/tmp/private.svg",
            ),
            app("Zulu", ApplicationOrigin::System, "org.Zulu_2-symbolic"),
        ]);
        let all = c.query(peer(1), &query("", "")).unwrap();
        assert_eq!(all.rows.len(), 2);
        assert_eq!(all.rows[0].name, "fr-Zulu");
        assert_eq!(all.rows[0].origin, ApplicationOrigin::System);
        assert_eq!(all.rows[0].icon, "org.Zulu_2-symbolic");
        assert_eq!(all.rows[1].origin, ApplicationOrigin::UserInstalled);
        assert!(all.rows[1].icon.is_empty());
        let bytes = serde_json::to_string(&all).unwrap();
        for forbidden in [
            "desktop_entry",
            "test.desktop",
            "/usr/",
            "/tmp/",
            "launch_argv",
        ] {
            assert!(!bytes.contains(forbidden));
        }
        for prefix in ["zU", "fr-z"] {
            assert_eq!(c.query(peer(1), &query(prefix, "")).unwrap().rows.len(), 1);
        }
        for icon in [
            "..",
            ".hidden",
            "../../foo",
            "file:///tmp/s",
            "a b",
            &"z".repeat(129),
        ] {
            assert!(app("Test", ApplicationOrigin::System, icon).icon.is_empty());
        }
    }
    #[test]
    fn unchanged_poll_retains_ids_but_change_rescan_search_or_disconnect_invalidates() {
        let mut c = ApplicationCatalogue::default();
        let a = app("Reader", ApplicationOrigin::System, "reader");
        c.replace_snapshot(vec![a.clone()]);
        let first = c.query(peer(1), &query("", "")).unwrap();
        let id = &first.rows[0].id;
        assert_eq!(id.len(), 32);
        c.replace_snapshot(vec![a.clone()]);
        let poll = c.query(peer(1), &query("", &first.generation)).unwrap();
        assert!(poll.unchanged && poll.rows.is_empty());
        assert!(c.activate(&peer(2), id).is_err());
        assert!(c.activate(&peer(1), id).is_ok());
        assert!(c.activate(&peer(1), id).is_err());
        let second = c.query(peer(1), &query("", &first.generation)).unwrap();
        assert!(!second.unchanged);
        let third = c.query(peer(1), &query("R", &first.generation)).unwrap();
        assert!(c.activate(&peer(1), &second.rows[0].id).is_err());
        let b = app("Book", ApplicationOrigin::UserInstalled, "book");
        c.replace_snapshot(vec![b, a]);
        assert!(c.activate(&peer(1), &third.rows[0].id).is_err());
        let changed = c.query(peer(1), &query("", &first.generation)).unwrap();
        assert_ne!(changed.generation, first.generation);
        c.disconnect(&peer(1));
        assert!(c.activate(&peer(1), &changed.rows[0].id).is_err());
    }
    #[test]
    fn catalogue_response_and_peer_limits_are_independent_of_approval_and_command_rows() {
        let mut c = ApplicationCatalogue::default();
        c.replace_snapshot(
            (0..MAX_DESKTOP_ENTRIES + 32)
                .map(|i| app(&format!("app{i:04}"), ApplicationOrigin::System, "app"))
                .collect(),
        );
        let all = c.query(peer(1), &query("", "")).unwrap();
        assert_eq!(all.rows.len(), MAX_DESKTOP_ENTRIES);
        assert!(serde_json::to_vec(&all).unwrap().len() < 512 * 1024);
        for i in 2..=MAX_COMMAND_PEERS {
            c.query(peer(i), &query("none", "")).unwrap();
        }
        assert_eq!(
            c.query(peer(99), &query("", "")).unwrap_err(),
            CommandStoreError::TooManyPeers
        );
        c.disconnect(&peer(2));
        assert!(c.query(peer(99), &query("", "")).is_ok());
    }
    #[test]
    fn catalogue_wire_validates_input_size_generation_and_closed_schema() {
        for raw in [
            r#"{"version":1,"query":"","known_generation":"0001"}"#,
            r#"{"version":1,"query":"","known_generation":"0"}"#,
            r#"{"version":1,"query":"","known_generation":"","path":"/bin/sh"}"#,
            r#"{"version":2,"query":"","known_generation":""}"#,
        ] {
            assert!(ApplicationCatalogueQuery::decode(raw.as_bytes()).is_err());
        }
        let too_long = serde_json::json!({"version":1,"query":"a".repeat(MAX_COMMAND_QUERY_BYTES+1),"known_generation":""});
        assert!(
            ApplicationCatalogueQuery::decode(&serde_json::to_vec(&too_long).unwrap()).is_err()
        );
    }
}
