import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import org.datakurator.ffdq.api.DQResponse;
import org.datakurator.ffdq.api.result.ComplianceValue;
import org.datakurator.ffdq.api.result.IssueValue;
import org.filteredpush.qc.georeference.DwCGeoRefDQ;
import org.filteredpush.qc.georeference.util.GEOUtil;
import org.json.simple.JSONArray;
import org.json.simple.JSONObject;
import org.json.simple.parser.JSONParser;

/**
 * Java oracle for the Step 16a spatial Tests: one JSON object per line ({"op": OP, "args": [...]})
 * on stdin, {"op", "args", "java": [state, value]} on stdout. Operations:
 * COUNTRYCODE (latitude, longitude, countryCode, bufferInMeters, sourceAuthority),
 * STATE (latitude, longitude, stateProvince, sourceAuthority, bufferInMeters),
 * CENTER (latitude, longitude, countryCode, uncertainty, bufferInMeters, sourceAuthority),
 * TM (latitude, longitude, scientificName, taxonIsMarine, geospatialLand, assumptionOnUnknownBiome,
 * bufferInMeters; asks the live WoRMS service, so it is not part of the stored parity data),
 * and the helpers NEARLAND (longitude, latitude, invert, bufferInMeters; the spatial part of
 * VALIDATION_COORDINATESTERRESTRIALMARINE_CONSISTENT, which needs the WoRMS service for the
 * rest) and KNOWNPRIMARY (name; GEOUtil.isPrimaryAloneKnown). Helpers answer ["BOOLEAN", "true"].
 * Build and run: see tools/java_oracle/README.md.
 */
public class SpatialOracle {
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
                    case "COUNTRYCODE": {
                        DQResponse<ComplianceValue> r =
                            DwCGeoRefDQ.validationCoordinatesCountrycodeConsistent(a[0], a[1], a[2], a[3], a[4]);
                        java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
                        java.add(r.getValue() == null ? null : r.getValue().getLabel());
                        break;
                    }
                    case "STATE": {
                        DQResponse<ComplianceValue> r =
                            DwCGeoRefDQ.validationCoordinatesStateprovinceConsistent(a[0], a[1], a[2], a[3], a[4]);
                        java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
                        java.add(r.getValue() == null ? null : r.getValue().getLabel());
                        break;
                    }
                    case "CENTER": {
                        DQResponse<IssueValue> r =
                            DwCGeoRefDQ.issueCoordinatesCenterofcountry(a[0], a[1], a[2], a[3], a[4], a[5]);
                        java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
                        java.add(r.getValue() == null ? null : r.getValue().getLabel());
                        break;
                    }
                    case "TM": {
                        DQResponse<ComplianceValue> r =
                            DwCGeoRefDQ.validationCoordinatesTerrestrialmarine(a[0], a[1], a[2], a[3], a[4], a[5], a[6]);
                        java.add(r.getResultState() == null ? null : r.getResultState().getLabel());
                        java.add(r.getValue() == null ? null : r.getValue().getLabel());
                        break;
                    }
                    case "NEARLAND":
                        java.add("BOOLEAN");
                        java.add(String.valueOf(GEOUtil.isOnOrNearLand(Double.parseDouble(a[0]),
                            Double.parseDouble(a[1]), Boolean.parseBoolean(a[2]), Double.parseDouble(a[3]))));
                        break;
                    case "KNOWNPRIMARY":
                        java.add("BOOLEAN");
                        java.add(String.valueOf(GEOUtil.isPrimaryAloneKnown(a[0])));
                        break;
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
