import 'package:dsh_client/dsh_client.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:webview_flutter/webview_flutter.dart';

import '../../l10n/l10n.dart';
import '../../remote/paired/paired_link.dart';
import '../../remote/ssh/ssh_link.dart';
import '../../state/connection_state.dart';
import '../../state/hosts_state.dart';
import '../../state/plugins_state.dart' show installedPluginsProvider;
import '../../state/settings_state.dart';
import '../../state/ui_mode_state.dart';
import 'local_web_screen.dart';
import 'web_target.dart';
import 'web_view_page.dart';

/// Where the active host's DSH Web can be opened from.
sealed class DshWebAccess {
  const DshWebAccess();
}

/// 本机: the on-device engine's `dsh web` ([LocalWebScreen] handles a
/// stopped engine itself).
final class LocalDshWeb extends DshWebAccess {
  const LocalDshWeb();
}

/// An SSH host: the remote `dsh web` through the app's local forward.
///
/// DSH's browser fence accepts any loopback Host, so the WebView can talk to
/// `127.0.0.1:<forward port>` directly; the launch token logs it in.
final class SshDshWeb extends DshWebAccess {
  const SshDshWeb(this.url, this.hostName);
  final Uri url;
  final String hostName;
}

/// A paired computer: its own `dsh web`, straight through the pairing entry.
///
/// No forward stands in the way (unlike SSH), so the page is the entry's own
/// address; [cookie] is the ticket the gateway wants before it lets the page
/// reach `dsh web`, and [WebViewPage] plants it before the first load.
final class PairedDshWeb extends DshWebAccess {
  const PairedDshWeb(this.url, this.hostName, this.cookie);

  final Uri url;
  final String hostName;

  /// The `dsh_remote_session` ticket, or null when the entry is open without
  /// one (a LAN source the gateway lets straight through).
  final WebViewCookie? cookie;
}

/// No web page for this host right now; [reason] says why.
final class NoDshWeb extends DshWebAccess {
  const NoDshWeb(this.reason);
  final String reason;
}

/// The active host's DSH Web, if it has one the app can reach.
final dshWebAccessProvider = Provider.autoDispose<DshWebAccess>((ref) {
  final host = ref.watch(activeHostProvider);
  switch (host.kind) {
    case HostKind.local:
      return const LocalDshWeb();
    case HostKind.paired:
      // The page is the computer's own `dsh web`, reachable as soon as the
      // gateway takes the link's ticket; before that there is nothing to show.
      ref.watch(hostLinkStatusProvider(host));
      final pairedLink = ref.watch(hostLinkProvider(host));
      final pairedName = ref.watch(hostNameProvider(host)) ?? appL10n.commonRemoteHost;
      if (pairedLink is! PairedHostLink) {
        return NoDshWeb(appL10n.webConnectHostFirst(pairedName));
      }
      final session = pairedLink.webSession;
      return PairedDshWeb(
        pairedLink.webBaseUri,
        pairedName,
        session == null
            ? null
            : WebViewCookie(name: DshRemoteSession.cookieName, value: session.value, domain: pairedLink.webBaseUri.host),
      );
    case HostKind.ssh:
      // Rebuild once the link connects (or reconnects to a new process).
      ref.watch(hostLinkStatusProvider(host));
      final link = ref.watch(hostLinkProvider(host));
      final name = ref.watch(hostNameProvider(host)) ?? appL10n.webSshHost;
      final port = link is SshHostLink ? link.localPort : null;
      final token = link is SshHostLink ? link.endpoint?.token : null;
      if (port == null || token == null) {
        return NoDshWeb(appL10n.webConnectHostFirst(name));
      }
      return SshDshWeb(localWebUri('http://127.0.0.1:$port', token), name);
  }
});

/// A page that decides how it is left for DSH Web: [openDshWeb] from inside
/// it (its rows that say 「在网页版编辑此项」) hands the target to [onOpen]
/// instead, which lands it and goes there when the page can be left — a page
/// whose own edits DSH Web would otherwise race (plugin_config_page.dart).
class DshWebOpenScope extends InheritedWidget {
  const DshWebOpenScope({super.key, required this.onOpen, required super.child});

  final void Function(DshWebTarget target) onOpen;

  static DshWebOpenScope? maybeOf(BuildContext context) => context.getInheritedWidgetOfExactType<DshWebOpenScope>();

  @override
  bool updateShouldNotify(DshWebOpenScope oldWidget) => false;
}

/// Opens the active host's official DSH Web, landing on [target]. In
/// 网页模式 the home page itself goes there (no second page on top). Inside
/// a [DshWebOpenScope] the page around decides.
void openDshWeb(BuildContext context, WidgetRef ref, {DshWebTarget target = const DshWebTarget()}) {
  if (DshWebOpenScope.maybeOf(context) case final scope?) {
    scope.onOpen(target);
    return;
  }
  // A plugin's entry id is no name its card has: name its bundle.
  if (target.pluginItem.isNotEmpty) target = target.withPluginNames(ref.read(installedPluginsProvider).value);
  if (ref.read(uiModeProvider).web) {
    ref.read(webOpenProvider.notifier).request(target);
    return;
  }
  final Widget page;
  switch (ref.read(dshWebAccessProvider)) {
    case LocalDshWeb():
      page = LocalWebScreen(target: target);
    case SshDshWeb(:final url, :final hostName):
      page = WebViewPage(
        url: url,
        title: context.l10n.webTitle,
        subtitle: hostName,
        externalDisabledReason: context.l10n.webSshAppOnly,
        // Android suspends the page in the background and its socket drops.
        reloadAfterBackground: const Duration(seconds: 60),
        dshWeb: true,
        phoneLayout: ref.read(settingsProvider).webPhoneLayout,
        openTarget: target,
      );
    case PairedDshWeb(:final url, :final hostName, :final cookie):
      page = WebViewPage(
        url: url,
        title: context.l10n.webTitle,
        subtitle: hostName,
        externalDisabledReason: context.l10n.webSshAppOnly,
        reloadAfterBackground: const Duration(seconds: 60),
        dshWeb: true,
        phoneLayout: ref.read(settingsProvider).webPhoneLayout,
        openTarget: target,
        gatewayCookie: cookie,
      );
    case NoDshWeb(:final reason):
      ScaffoldMessenger.maybeOf(context)?.showSnackBar(SnackBar(content: Text(reason)));
      return;
  }
  Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => page));
}

/// its navigator is gone.
