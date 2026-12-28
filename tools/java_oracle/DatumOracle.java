import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.TreeMap;
import org.datakurator.ffdq.api.DQResponse;
import org.datakurator.ffdq.api.result.AmendmentValue;
import org.datakurator.ffdq.api.result.ComplianceValue;
import org.filteredpush.qc.georeference.DwCGeoRefDQ;
import org.filteredpush.qc.georeference.util.GEOUtil;
import org.json.simple.JSONArray;
import org.json.simple.JSONObject;
import org.json.simple.parser.JSONParser;

/**
 * Java oracle for the Step 13b Tests. With the argument "dump" it writes the geographic EPSG
 * tables of GEOUtil (names to codes, case and space insensitive names to codes, for geographic
 * CRSs, datums and ellipsoids) as one JSON object. Otherwise it reads one JSON object per line
 * ({"op": LABEL, "args": [...]}) from stdin and writes {"op", "args", "java": [state, value]};
 * the value of an Amendment is a JSON object of term to value. Arguments are in the Java
 * signature order, Parameters last. Build and run: see tools/java_oracle/README.md.
 */
public class DatumOracle {
    private static JSONObject sorted(Map<String, String> map) {
        JSONObject out = new JSONObject();
        out.putAll(new TreeMap<>(map));
        return out;
    }

    @SuppressWarnings("unchecked")
    private static void dump(PrintStream out) throws Exception {
        GEOUtil.setupGeographicEPSGCodesList();
        JSONObject all = new JSONObject();
        for (String name : new String[] {
                "geographicEPSGNamesCodes", "geographicDatumEPSGNamesCodes",
                "geographicEllipsoidEPSGNamesCodes", "geographicEPSGNamesCodesCI",
                "geographicDatumEPSGNamesCodesCI", "geographicEllipsoidEPSGNamesCodesCI"}) {
            @SuppressWarnings("unchecked")
            Map<String, String> map = (Map<String, String>) GEOUtil.class.getField(name).get(null);
            all.put(name, sorted(map));
        }
        out.println(all.toJSONString());
    }

    @SuppressWarnings("unchecked")
    public static void main(String[] argv) throws Exception {
        PrintStream out = new PrintStream(System.out, false, "UTF-8");
        if (argv.length > 0 && argv[0].equals("dump")) {
            dump(out);
            out.flush();
            return;
        }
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
                DQResponse<?> r;
                switch (op) {
                    case "VALIDATION_COUNTRYCODE_STANDARD":
                        r = DwCGeoRefDQ.validationCountrycodeStandard(a[0]);
                        break;
                    case "VALIDATION_GEODETICDATUM_STANDARD":
                        r = DwCGeoRefDQ.validationGeodeticdatumStandard(a[0]);
                        break;
                    case "AMENDMENT_GEODETICDATUM_STANDARDIZED":
                        r = DwCGeoRefDQ.amendmentGeodeticdatumStandardized(a[0]);
                        break;
                    case "AMENDMENT_GEODETICDATUM_ASSUMEDDEFAULT":
                        r = DwCGeoRefDQ.amendmentGeodeticdatumAssumeddefault(a[0], a[1], a[2], a[3], a[4]);
                        break;
                    default:
                        throw new IllegalArgumentException(op);
                }
                java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
                Object value = r.getValue();
                if (value == null) {
                    java.add(null);
                } else if (value instanceof ComplianceValue) {
                    java.add(((ComplianceValue) value).getLabel());
                } else {
                    JSONObject object = new JSONObject();
                    object.putAll(((AmendmentValue) value).getObject());
                    java.add(object);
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
