// Vanta Studio order form -> Google Sheets
// Paste this into Extensions > Apps Script in the target spreadsheet, save, then deploy as a Web App.
// Execute as: Me | Access: Anyone (or Anyone with the link, depending on Google UI).
const SPREADSHEET_ID = '1FYGTFHC_aL_TAnSD8z2WrLcanOSqFUcSPL0ike7fLgw';
const SHEET_NAME = 'Orders';

function doPost(e) {
  try {
    const data = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    const spreadsheet = SpreadsheetApp.openById(SPREADSHEET_ID);
    let sheet = spreadsheet.getSheetByName(SHEET_NAME);
    if (!sheet) sheet = spreadsheet.insertSheet(SHEET_NAME);
    if (sheet.getLastRow() === 0) {
      sheet.appendRow(['Submitted At', 'Name / Username', 'Service', 'Project Details']);
      sheet.setFrozenRows(1);
    }
    sheet.appendRow([
      data.submittedAt ? new Date(data.submittedAt) : new Date(),
      String(data.name || ''),
      String(data.service || ''),
      String(data.details || '')
    ]);
    return ContentService.createTextOutput(JSON.stringify({ ok: true }))
      .setMimeType(ContentService.MimeType.JSON);
  } catch (error) {
    return ContentService.createTextOutput(JSON.stringify({ ok: false, error: String(error) }))
      .setMimeType(ContentService.MimeType.JSON);
  }
}
