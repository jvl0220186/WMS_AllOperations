import "package:flutter/material.dart";

import "app.dart";
import "flavor.dart";

void main() {
  const raw = String.fromEnvironment("APP_FLAVOR", defaultValue: "guardia");
  const apiBase = String.fromEnvironment("API_BASE", defaultValue: "http://localhost:8000");
  runApp(WmsApp(flavor: flavorFrom(raw), apiBase: apiBase));
}
