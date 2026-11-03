"""Finder droplet: no main window, offline conversions, then automatic exit."""

from collections import deque
import logging
from pathlib import Path
from threading import Thread

import objc
from Foundation import NSObject, NSURL
from AppKit import (
    NSAlert, NSApplication, NSApplicationActivationPolicyAccessory,
    NSApplicationDelegateReplySuccess, NSModalResponseOK, NSOpenPanel, NSWorkspace,
)
from PyObjCTools import AppHelper

from converter import convert
from cocoa_protocols import selector_for_protocol


def protocol_method(name):
    return selector_for_protocol(objc, "NSApplicationDelegate", name)


class DropletDelegate(NSObject, protocols=[objc.protocolNamed("NSApplicationDelegate")]):
    def init(self):
        self = objc.super(DropletDelegate, self).init()
        if self is not None:
            self.pending = deque()
            self.outputs = []
            self.busy = self.launched = self.received_files = False
        return self

    @protocol_method(b"applicationShouldOpenUntitledFile:")
    def applicationShouldOpenUntitledFile_(self, application):
        return False

    @protocol_method(b"applicationDidFinishLaunching:")
    def applicationDidFinishLaunching_(self, notification):
        self.launched = True
        AppHelper.callLater(0.35, self.initial_open)
        self.start_next()

    @protocol_method(b"application:openFiles:")
    def application_openFiles_(self, application, names):
        self.received_files = True
        self.pending.extend(Path(str(name)) for name in names)
        application.replyToOpenOrPrint_(NSApplicationDelegateReplySuccess)
        self.start_next()

    @objc.python_method
    def initial_open(self):
        if self.received_files or self.busy or self.pending:
            return
        # Double-clicking the icon is a convenience fallback, not a window.
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        panel = NSOpenPanel.openPanel()
        panel.setTitle_("Choisir les CSV à convertir en PTX")
        panel.setAllowedFileTypes_(["csv"])
        panel.setCanChooseDirectories_(False)
        panel.setAllowsMultipleSelection_(True)
        if panel.runModal() == NSModalResponseOK:
            self.pending.extend(Path(str(url.path())) for url in panel.URLs())
        self.start_next()
        if not self.busy and not self.pending:
            self.finish_if_idle()

    @objc.python_method
    def start_next(self):
        if not self.launched or self.busy or not self.pending:
            return
        source = self.pending.popleft()
        self.busy = True

        def work():
            try:
                output, report = convert(source)
                logging.info("PTX créé : %s (%s groupes)", output, report["group_count"])
                AppHelper.callAfter(self.completed, source, output, None)
            except Exception as error:
                logging.exception("Conversion impossible : %s", source)
                AppHelper.callAfter(self.completed, source, None, str(error))

        Thread(target=work, name="CSV to PTX conversion", daemon=False).start()

    @objc.python_method
    def completed(self, source, output, error):
        # All Cocoa actions stay on the main thread; busy remains true while
        # the alert's nested run loop may receive additional Finder drops.
        if error:
            NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
            alert = NSAlert.alloc().init()
            alert.setMessageText_(f"Impossible de convertir {source.name}")
            alert.setInformativeText_(error)
            alert.addButtonWithTitle_("OK")
            alert.runModal()
        else:
            self.outputs.append(NSURL.fileURLWithPath_(str(output)))
        self.busy = False
        self.start_next()
        if not self.busy and not self.pending:
            AppHelper.callLater(0.35, self.finish_if_idle)

    @objc.python_method
    def finish_if_idle(self):
        if self.busy or self.pending:
            return
        if self.outputs:
            NSWorkspace.sharedWorkspace().activateFileViewerSelectingURLs_(self.outputs)
        NSApplication.sharedApplication().terminate_(None)


def main():
    application = NSApplication.sharedApplication()
    application.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    delegate = DropletDelegate.alloc().init()
    application.setDelegate_(delegate)
    AppHelper.runEventLoop(installInterrupt=False)
