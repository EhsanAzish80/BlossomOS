# Using the Blossom desktop

This guide is for the ARM64 development desktop running labwc. The installed-package checks cover a single display in a virtual machine. Use the package record to see which Settings pages and devices were exercised on that guest. [Desktop package checks](DAILY_DESKTOP_ARM64.md)

## Open a program or a file

- Click **Browser** in the dock to open Firefox, or **Files** to browse your home folder. Open **Workspace** inside your home folder to find files Blossom creates.
- Click **Applications** to search the installed programs the launcher supports. In the new catalogue panel, select a result by name and icon. User-installed entries carry a label. If the list changes before you launch one, select it again from the refreshed list.
- Click the flower or press **Super+Space** to open the command bar. Type `fire`, select Firefox and press **Enter**. The local app row opens Firefox directly. **Esc** closes the bar. If the host Mac opens Spotlight, use the flower inside the VM.
- To read a short note, enter its exact filename in the command bar, including the extension, and select **Read-only preview**. This works for UTF-8 `.txt` and `.md` files up to 8 KiB directly inside **Workspace**. Use the arrow or Page keys to scroll and **Esc** to close. Use **Files** for other documents.
- Drag a title bar to move a window. Drag it to a screen edge to snap it. The title-bar buttons minimize, maximize and close the window. Click a minimized window in the dock to restore it. [Window-management checks](history/ARM64_LABWC_IMAGE_GATE_EVIDENCE.md)

## Create one workspace file

For example, enter `create notes.txt containing Interview at 10` in the command bar. Choose the row labelled **Parsed directly** and press **Enter**. Blossom reads the filename and content directly from this request.

In the separate approval window, compare **You asked** with **Blossom will**. For this example, the destination should end in `Workspace/notes.txt` and the complete file contents should read `Interview at 10`. Choose **Deny** if either differs. To proceed, choose **Approve once** and enter your own Blossom account password in the separate authentication dialog. A rejection or expired preview ends that attempt. Start a fresh request if you still want the file. After **Completed and verified**, open **Files → Workspace** to inspect it. An existing file with the same name is preserved. [Installed exact-effect check](history/EXACT_EFFECT_INSTALLED_PACKAGE_EVIDENCE.md)

The default desktop offers local app launch, read-only note previews and directly parsed file creation. On a qualification image with model routing enabled, selecting **Ask Blossom** sends the request to the local model. Typing alone leaves the model idle. A model-generated proposal still goes through the separate approval window. The current agent action is creating one file. For ordinary browsing, editing or moving files yourself, use the file manager and editor.

## Change desktop settings

Open the combined **Quick settings** control in the top bar and choose **All settings**. You can also find **Settings** in Applications. Use **Find a setting** to filter the sidebar. **Network**, **Sound** and **Bluetooth** open the related desktop tools. **Storage** shows filesystem space. **About** shows details of the running guest.

Additional pages depend on the installed shell package. The Date & Time page in package release 14 adds 12-hour and 24-hour time and a date format for your top bar. Release 15 source adds a Displays page for reading the connected outputs and their current settings. Display mode changes and a timed revert are pending. Installation and runtime results for newer pages belong to the [desktop package record](DAILY_DESKTOP_ARM64.md).

In shell package release 17, **Default Applications** shows which app opens plain text, folders and web links for your account. To use the packaged app, select its button. HTTP and HTTPS have separate settings. Select **Refresh defaults** after changing an association in another application.

## Lock or end the session

Press **Super+L**, or choose **Lock** from the system menu. Unlock with your Blossom account password. Locking during an approval cancels the request. To continue that work, open the command bar after unlocking and review a new preview. Save open work before choosing **Log Out**, **Restart** or **Shut Down**. [Lock and approval evidence](history/SCREEN_LOCK_INSTALLED_PACKAGE_EVIDENCE.md)
