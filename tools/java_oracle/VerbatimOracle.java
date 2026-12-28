import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import org.datakurator.ffdq.api.DQResponse;
import org.datakurator.ffdq.api.result.AmendmentValue;
import org.filteredpush.qc.georeference.DwCGeoRefDQ;
import org.filteredpush.qc.georeference.util.GEOUtil;
import org.json.simple.JSONArray;
import org.json.simple.JSONObject;
import org.json.simple.parser.JSONParser;

/**
 * Java oracle for the Step 14 Tests. Reads one JSON object per line ({"op": OP, "args": [...]})
 * from stdin and writes {"op", "args", "java": [state, value]}; the value of an Amendment is a
 * JSON object of term to value. Operations: the three Amendment labels (arguments in the Java
 * signature order), "PARSE" (GEOUtil.parseVerbatimLatLongToDecimalDegree; the value is the
 * Double.toString of the result or null) and "SIMPLIFY" (GEOUtil.simplifyVerbatimCoordinate; the
 * value is the string). A throwing call is recorded as ["EXCEPTION", class name]. Run with
 * -Duser.language=en -Duser.country=US: Java's NumberFormat groups digits by locale. Build and
 * run: see tools/java_oracle/README.md.
 */
public class VerbatimOracle {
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
                DQResponse<AmendmentValue> r = null;
                switch (op) {
                    case "AMENDMENT_COORDINATES_FROM_VERBATIM":
                        r = DwCGeoRefDQ.amendmentCoordinatesFromVerbatim(a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7]);
                        break;
                    case "AMENDMENT_MINDEPTHMAXDEPTH_FROM_VERBATIM":
                        r = DwCGeoRefDQ.amendmentMindepthMaxdepthFromVerbatim(a[0], a[1], a[2]);
                        break;
                    case "AMENDMENT_MINELEVATIONMAXELEVATION_FROM_VERBATIM":
                        r = DwCGeoRefDQ.amendmentMinelevationMaxelevationFromVerbatim(a[0], a[1], a[2]);
                        break;
                    case "PARSE": {
                        Double d = GEOUtil.parseVerbatimLatLongToDecimalDegree(a[0]);
                        java.add("RUN_HAS_RESULT");
                        java.add(d == null ? null : d.toString());
                        break;
                    }
                    case "SIMPLIFY":
                        java.add("RUN_HAS_RESULT");
                        java.add(GEOUtil.simplifyVerbatimCoordinate(a[0]));
                        break;
                    default:
                        throw new IllegalArgumentException(op);
                }
                if (r != null) {
                    java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
                    AmendmentValue value = r.getValue();
                    if (value == null) {
                        java.add(null);
                    } else {
                        JSONObject object = new JSONObject();
                        object.putAll(value.getObject());
                        java.add(object);
                    }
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
