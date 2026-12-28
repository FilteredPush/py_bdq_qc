import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import org.datakurator.ffdq.api.DQResponse;
import org.datakurator.ffdq.api.result.AmendmentValue;
import org.datakurator.ffdq.api.result.ComplianceValue;
import org.filteredpush.qc.georeference.DwCGeoRefDQ;
import org.filteredpush.qc.georeference.GeoRefSourceAuthority;
import org.filteredpush.qc.georeference.util.CountryLookup;
import org.filteredpush.qc.georeference.util.GEOUtil;
import org.json.simple.JSONArray;
import org.json.simple.JSONObject;
import org.json.simple.parser.JSONParser;

/**
 * Java oracle for the local (no Getty TGN) logic of the Step 15 Tests: reads one JSON object per
 * line ({"op": OP, "args": [...]}) from stdin and writes {"op", "args", "java": [...]}. Ops:
 * CODE2MATCHED, CODE2, CODE3, NAMEFROMCODE, DATAHUB, NECOUNTRY (the CountryLookup and GEOUtil
 * helpers, one string argument), SOURCE (GeoRefSourceAuthority: the authority name, or
 * "INVALID_SOURCE" if the string is rejected), and the Tests AMENDMENT_COUNTRYCODE_STANDARDIZED,
 * VALIDATION_COUNTRY_FOUND (the sourceAuthority is the second argument; use NaturalEarth or
 * datahub, an invalid or unsupported authority, or an empty country, never the Getty TGN) and
 * VALIDATION_COUNTRYCOUNTRYCODE_CONSISTENT (only arguments for which Java does not ask the Getty
 * TGN). A "java" value is [state, value] for Tests and [value] for helpers.
 * Build and run: see tools/java_oracle/README.md.
 */
public class CountryOracle {
    @SuppressWarnings("unchecked")
    public static void main(String[] argv) throws Exception {
        PrintStream out = new PrintStream(System.out, false, "UTF-8");
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        JSONParser parser = new JSONParser();
        String line;
        while ((line = in.readLine()) != null) {
            if (line.isBlank()) continue;
            JSONObject row = (JSONObject) parser.parse(line);
            String op = (String) row.get("op");
            JSONArray args = (JSONArray) row.get("args");
            String[] a = new String[args.size()];
            for (int i = 0; i < a.length; i++) a[i] = (String) args.get(i);
            JSONArray java = new JSONArray();
            try {
                switch (op) {
                    case "CODE2MATCHED":
                        java.add(CountryLookup.codeTwoLetterMatched(a[0]));
                        break;
                    case "CODE2":
                        java.add(CountryLookup.lookupCode2FromCodeName(a[0]));
                        break;
                    case "CODE3":
                        java.add(CountryLookup.lookupCode3FromCodeName(a[0]));
                        break;
                    case "NAMEFROMCODE":
                        java.add(CountryLookup.lookupCountryFromCode(a[0]));
                        break;
                    case "DATAHUB":
                        java.add(CountryLookup.countryExistsHasCode(a[0]));
                        break;
                    case "NECOUNTRY":
                        java.add(GEOUtil.isCountryKnown(a[0]));
                        break;
                    case "SOURCE":
                        try {
                            java.add(new GeoRefSourceAuthority(a[0]).getAuthority().name());
                        } catch (Exception e) {
                            java.add("INVALID_SOURCE");
                        }
                        break;
                    case "AMENDMENT_COUNTRYCODE_STANDARDIZED": {
                        DQResponse<AmendmentValue> r = DwCGeoRefDQ.amendmentCountrycodeStandardized(a[0]);
                        java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
                        if (r.getValue() == null) {
                            java.add(null);
                        } else {
                            JSONObject object = new JSONObject();
                            object.putAll(r.getValue().getObject());
                            java.add(object);
                        }
                        break;
                    }
                    case "VALIDATION_COUNTRY_FOUND":
                    case "VALIDATION_COUNTRYCOUNTRYCODE_CONSISTENT": {
                        DQResponse<ComplianceValue> r = op.equals("VALIDATION_COUNTRY_FOUND")
                            ? DwCGeoRefDQ.validationCountryFound(a[0], a[1])
                            : DwCGeoRefDQ.validationCountryCountrycodeConsistent(a[0], a[1]);
                        java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
                        java.add(r.getValue() == null ? null : r.getValue().getLabel());
                        break;
                    }
                    default:
                        throw new IllegalArgumentException(op);
                }
            } catch (Throwable t) {
                java.clear();
                java.add("EXCEPTION");
                java.add(t.getClass().getSimpleName());
            }
            JSONObject res = new JSONObject();
            res.put("op", op);
            res.put("args", args);
            res.put("java", java);
            out.println(res.toJSONString());
        }
        out.flush();
    }
}
