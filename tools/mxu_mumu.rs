fn maapcr_mumu_config(raw: &str) -> String {
    fn patch(raw: &str) -> Option<String> {
        use serde_json::Value;
        let mut root: Value = serde_json::from_str(raw).ok()?;
        let mumu = root.pointer_mut("/extras/mumu")?.as_object_mut()?;
        if !mumu.get("enable")?.as_bool()? || mumu.contains_key("app_package") {
            return None;
        }
        mumu.insert("app_package".into(), Value::from("com.bilibili.priconne"));
        serde_json::to_string(&root).ok()
    }
    patch(raw).unwrap_or_else(|| raw.to_owned())
}
