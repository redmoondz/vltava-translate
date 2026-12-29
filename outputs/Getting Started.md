# Vltava Translate for Safari

## First run on this Mac

1. Install [Userscripts by Justin Wasack](https://apps.apple.com/cz/app/userscripts/id1463298887?platform=mac). This free Safari extension hosts the script. It does not provide the translation engine.
2. Open Userscripts. Use its script folder selector to choose this project's **outputs** folder, or copy **VltavaTranslate.user.js** into its current scripts folder in Finder. Copy only the script if you already use other scripts. Keep the two launch commands in this project's outputs folder.
3. In Safari > Settings > Extensions enable Userscripts. Grant access to the sites you want translated and allow 127.0.0.1 if prompted. Open the Userscripts toolbar popup once to refresh its script list. Check that Vltava Translate is enabled. Reload any page that was already open.
4. Double-click **Start Local.command**. Leave its Terminal window open. The local process binds only to 127.0.0.1 on port 17831. Use Control-C to stop. There is no login item.
5. Visit [Prague public transport](https://pid.cz/jizdne-a-tarif/). Click the CS pill at the top right and choose Russian or English. Original restores the page without a reload. Escape closes the panel. If the pill covers a control, scroll the page or disable the script for that site.

## Reading

- **Always translate Czech** applies to future pages tagged as Czech. Russian is the initial choice. Selecting another language saves that target. Pages on a .cz host with other or missing language tags get a manual button only.
- **Never on this site** blocks automatic translation for this hostname. Manual use still works.
- **On this Mac** is the default and clears the global cloud preference. The model exits after 20 seconds without work. A small helper remains until you close it.
- **Azure** selects online translation for the current page. Changing the engine on a translated page immediately retranslates the visible text. **Use Azure across sites** also selects Azure on future pages. Leave this unchecked to keep cloud use local to your current page.
- A **!** can indicate an error or text left in the original language because a number or currency check failed. Open the panel for details. Confirm prices, dates, eligibility, identification and legal requirements in the original.
- The script translates ordinary text nodes near the viewport. It skips editable fields, hidden elements, code and frames. It does not translate screenshots, PDFs, canvas content, closed shadow roots, or text nodes over 4,000 characters. Text split by markup can lose context. Some sites may reset their own text.

## Optional Microsoft Translator F0

1. Open [Create a Translator resource](https://portal.azure.com/#create/Microsoft.CognitiveServicesTextTranslation) and sign in. You need an active Azure subscription. New account setup may require a phone and card. Read the [account terms](https://azure.microsoft.com/en-us/pricing/purchase-options/azure-account) before activating a billing plan.
2. Choose the standalone Translator resource, a subscription and a resource group. Suggested group name is **vltava-translate**. Use **West Europe** if offered or **Global**, a unique resource name and **Free F0**. Verify the review screen before selecting Create. If only S1 is offered, stop and check for an existing F0 resource. One F0 resource is available per subscription.
3. After deployment open the resource's **Keys and Endpoint** page. Keep the key private. Never paste the key into chat, web pages, the userscript, logs or Git.
4. Save the key under `AZURE_TRANSLATOR_KEY` in the private `.env` file at the project root. For a regional resource set `AZURE_TRANSLATOR_REGION` to its region code, for example `westeurope`. Leave the region blank for Global. Keep this file outside the Userscripts folder. Environment variables take precedence. Stop the offline launcher with Control-C and open **Start with Azure.command**. Restart it after editing the file. Without a configured key it prompts in Terminal. **Start Local.command** always ignores the Azure configuration.
5. On the public PID test page choose Azure, then Russian. Confirm the result before enabling any automatic cloud setting. Azure mode uses the [European data endpoint](https://learn.microsoft.com/en-us/azure/ai-services/translator/region-support). The app does not change your subscription. If you update from an older version, restart the helper, refresh Userscripts and reload your tabs. Replace any separately copied script with the new version.

F0 stops at 2 million characters per subscription month. S1 charges from the first character after switching. The helper does not know your resource tier. Verify F0 in the portal and check usage there. Each target is billed separately. [Microsoft FAQ](https://www.microsoft.com/en-us/translator/business/faq/) · [Resource guide](https://learn.microsoft.com/en-us/azure/ai-services/translator/how-to/create-translator-resource)

## When the free quota runs out

If Microsoft returns [error 403001](https://learn.microsoft.com/en-us/azure/ai-services/translator/text-translation/reference/status-response-codes), the panel opens with two choices.

- **Use Mac temporarily** continues in the same language with OPUS on this Mac. The pause applies across sites. The previous Azure preference, automatic translation and site exceptions stay in place.
- **Keep original** restores the current page. No temporary preference is saved.

Keep **Start with Azure.command** running. It can translate locally during the pause. The next translation at least 24 hours later checks Azure with a fixed three-character test word. No page text goes into this check. There are no scheduled background requests. **Check now** requests an earlier check. A successful response restores the previous engine preference. A one-page Azure selection stays limited to that page. Other open tabs refresh their choice when they need new text. A failed check keeps translation local.

To stay local indefinitely select **On this Mac**. This clears the saved cloud preference and stops the temporary checks. HTTP 429 means too many requests. Wait and select the language again. Authentication failures and throttling never trigger a monthly pause.

## Privacy and troubleshooting

With Azure selected, readable page text may include personal information even if inputs are excluded. Avoid sending sensitive pages. [Microsoft's data guidance](https://learn.microsoft.com/en-us/azure/ai-foundry/responsible-ai/translator/data-privacy-security). The helper sends text and required API headers. It does not send the page address or cookies. Translation results stay in a bounded in-memory cache for the open page. Website code can see translated DOM text.

The local HTTP interface rejects ordinary browser origins and has no cross-origin permission. It is intended for a trusted, single-user Mac. Other native processes on this account may still call it. Quit the Azure helper when not in use.

If the helper is unavailable, check the Terminal window and the Userscripts website permissions. Only run one helper at a time. If translations look stale, choose Original and reload the page. Uninstall by stopping the helper and removing the script from Userscripts. No Apple system files were modified.
