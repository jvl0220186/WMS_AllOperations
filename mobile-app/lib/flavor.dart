enum AppFlavor { guardia, recibo, bodega }

AppFlavor flavorFrom(String raw) {
  switch (raw) {
    case "recibo":
      return AppFlavor.recibo;
    case "bodega":
      return AppFlavor.bodega;
    default:
      return AppFlavor.guardia;
  }
}

String flavorLabel(AppFlavor flavor) {
  switch (flavor) {
    case AppFlavor.guardia:
      return "Guardia";
    case AppFlavor.recibo:
      return "Recibo";
    case AppFlavor.bodega:
      return "Bodega";
  }
}
