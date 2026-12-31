# Vltava Translate for Safari

## First run

1. Install the free [Userscripts extension](https://apps.apple.com/app/userscripts/id1463298887) and open it once. In Safari → Settings → Extensions, enable Userscripts for the sites you want to translate.
2. [Download the Apple silicon ZIP](https://github.com/redmoondz/vltava-translate/releases/download/v1.6.1/Vltava-Translate-1.6.1-arm64.zip), unzip it, move **Vltava Translate** to Applications and open it.
3. Click **Install for Safari**. If you already use a custom Userscripts folder, choose **Choose folder…** instead. Open the Userscripts toolbar menu once, wait for it to load, then reload a [Czech page](https://pid.cz/jizdne-a-tarif/).
4. Click **CS** on the page, choose an engine and open the language menu next to **Original**. Click **Original** to switch back. Closing the setup window keeps the app in the menu bar.

This release requires Apple silicon and macOS 14 or newer. It is locally signed without Apple notarization. If macOS blocks launch, check the download source and follow [Apple's instructions](https://support.apple.com/en-us/102445) only if you trust the build.

If the app cannot access the default folder, use **Choose folder…** and select the folder shown in Userscripts. If another version of the script exists there, move it aside before installing. No unrelated scripts are replaced. Only run one helper at a time.

## Missing Safari script

If a warning appears in the menu bar, open Vltava Translate. When a saved folder is missing, click **Choose folder…** and select the folder shown in Userscripts. If only the script is missing, use **Install for Safari** to reinstall it in the saved folder or choose another folder. Reopening the window checks the location again.

## Login and updates

Starting with 1.0.0, the first launch asks whether to open Vltava when you sign in. Change **Open at Login** in the menu bar at any time. Login starts the helper without opening Setup.

The app checks GitHub Releases daily. Turn off automatic checks in the menu bar to avoid background update requests. You can also choose **Check for Updates…** there. Checks send no page content or API keys. Local translation works offline.

From 1.5.0 onward the Mac app downloads a smaller delta when available. If it cannot apply or verify the changes, it downloads the full archive automatically. You may see the progress bar start over. For manual installation always use the full Apple silicon ZIP.

Only stable versions are offered by default. Select **Include beta versions** in the app window to also receive prereleases. Install to download and restart, ask for a reminder in 24 hours, or skip that release. The app refreshes its unchanged Safari script in the saved folder. If you have edited the script, back it up and move it aside before reinstalling.

## Brno iD tickets

After updating, reload the Czech Brno ticket purchase page. Known fare and ticket medium labels are translated in the browser in both modes. Dates, times, zone numbers and masked identifiers stay as written. Other text follows the selected translation engine and its safety checks. Use **Original** to verify the terms before purchase.

## Reading

- Drag the language button to move it. Drag within the outer 15% of the screen. Release to snap to the nearest edge and save its position across sites. A click opens or closes the panel. The panel opens above the button when there is more room there.
- **Always translate Czech** applies to future pages tagged as Czech. The first supported macOS language is selected initially. Your selection is saved across sites. The language menu supports English names, native names and codes. Pages on a .cz host with other or missing language tags get a manual button only.
- **Never on this site** blocks automatic translation for this hostname. Manual use still works.
- **On this Mac** supports only English and Russian offline. Selecting it affects the current page only. Your saved Azure preference stays unchanged. The model exits after 20 seconds without work. A small helper remains until you close it.
- **Azure** selects online translation for the current page. Changing the engine on a translated page immediately retranslates the visible text. **Use Azure across sites** also selects Azure on future pages. Leave this unchecked to keep cloud use local to your current page.
- A **!** can indicate an error or text left in the original language because a number or currency check failed. Open the panel for details. Confirm prices, dates, eligibility, identification and legal requirements in the original.
- The script translates ordinary text nodes near the viewport. It skips editable fields, hidden elements, code and frames. It does not translate screenshots, PDFs, canvas content, closed shadow roots, or text nodes over 4,000 characters. Text split by markup can lose context. Some sites may reset their own text.

## Optional Microsoft Translator F0

1. Open [Create a Translator resource](https://portal.azure.com/#create/Microsoft.CognitiveServicesTextTranslation) and sign in. You need an active Azure subscription. New account setup may require a phone and card. Read the [account terms](https://azure.microsoft.com/en-us/pricing/purchase-options/azure-account) before activating a billing plan.
2. Choose the standalone Translator resource, a subscription and a resource group. Suggested group name is **vltava-translate**. Use **Global**, a unique resource name and **Free F0**. Verify the review screen before selecting Create. If only S1 is offered, stop and check for an existing F0 resource. One F0 resource is available per subscription.
3. After deployment open the resource's **Keys and Endpoint** page. Keep the key private. Never paste the key into chat, web pages, the userscript, logs or Git.
4. For this release's key-only setup, create a **Global** Translator resource. Enter its API key in the app and click **Connect**. Keys entered here are stored in macOS Keychain. Use **Change key** to replace one or **Disconnect** to remove it. Choosing a key does not enable translation across sites.
5. On the public PID test page choose Azure, then Russian. Confirm the result before enabling any automatic cloud setting. Azure mode uses the [European data endpoint](https://learn.microsoft.com/en-us/azure/ai-services/translator/region-support). The app does not change your subscription.

F0 stops at 2 million characters per subscription month. S1 charges from the first character after switching. The helper does not know your resource tier. Verify F0 in the portal and check usage there. Each target is billed separately. [Microsoft FAQ](https://www.microsoft.com/en-us/translator/business/faq/) · [Resource guide](https://learn.microsoft.com/en-us/azure/ai-services/translator/how-to/create-translator-resource)

## When the free quota runs out

If Microsoft returns [error 403001](https://learn.microsoft.com/en-us/azure/ai-services/translator/text-translation/reference/status-response-codes), the panel opens with two choices.

- **Use Mac temporarily** continues in the same language with OPUS on this Mac. The pause applies across sites. The previous Azure preference, automatic translation and site exceptions stay in place.
- **Keep original** restores the current page. No temporary preference is saved.

Leave Vltava Translate running in the menu bar. It can translate locally during the pause. The next translation at least 24 hours later checks Azure with a fixed three-character test word. No page text goes into this check. There are no scheduled background requests. **Check now** requests an earlier check. A successful response restores the previous engine preference. A one-page Azure selection stays limited to that page. Other open tabs refresh their choice when they need new text. A failed check keeps translation local.

To make local translation the default, uncheck **Use Azure across sites**. During a quota pause this also stops temporary checks. HTTP 429 means too many requests. Wait and select the language again. Authentication failures and throttling never trigger a monthly pause.

## Privacy and troubleshooting

With Azure selected, readable page text may include personal information even if inputs are excluded. Avoid sending sensitive pages. [Microsoft's data guidance](https://learn.microsoft.com/en-us/azure/ai-foundry/responsible-ai/translator/data-privacy-security). The helper sends text and required API headers. It does not send the page address or cookies. Translation results stay in a bounded in-memory cache for the open page. Website code can see translated DOM text.

The local HTTP interface rejects ordinary browser origins and has no cross-origin permission. It is intended for a trusted, single-user Mac. Other native processes on this account may still call it. Quit the Azure helper when not in use.

If the helper is unavailable, open Vltava Translate in the menu bar and choose **Restart Helper**. Check Userscripts website permissions and allow the local connection if prompted. If translations look stale, choose Original and reload the page. To uninstall, disconnect Azure, quit the menu app, remove the script from Userscripts and move the application to Trash.
